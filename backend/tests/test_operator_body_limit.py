from fastapi.testclient import TestClient
from app.main import app

def test_internal_body_limit():
    client = TestClient(app)
    result = client.post("/events/00000000-0000-4000-8000-000000000001/observations",
                         content=b"x" * 65537)
    assert result.status_code == 413
