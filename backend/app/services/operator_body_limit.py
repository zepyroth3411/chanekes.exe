"""Bound request bodies before parsing private event operations."""
from starlette.responses import JSONResponse

class OperatorBodyLimit:
    def __init__(self, app, max_bytes=65536):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "").strip("/").split("/")
        if (scope["type"] != "http" or scope.get("method") != "POST" or
                len(path) != 3 or path[0] != "events" or
                path[2] not in ("observations", "evaluate")):
            return await self.app(scope, receive, send)
        chunks = []
        size = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_bytes:
                return await JSONResponse({"detail": "Request body too large"}, status_code=413)(scope, receive, send)
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        delivered = False
        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
        return await self.app(scope, replay, send)
