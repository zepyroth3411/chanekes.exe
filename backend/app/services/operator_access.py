"""Fail closed for experimental operator endpoints."""
import os
from secrets import compare_digest
from fastapi import Header, HTTPException

def require_operator(authorization: str | None = Header(default=None)):
    token = os.getenv("NEXUS_OPERATOR_TOKEN")
    if not token:
        raise HTTPException(503, detail="Operator access not configured")
    if not authorization or not compare_digest(authorization.encode(), ("Bearer " + token).encode()):
        raise HTTPException(401, detail="Operator authorization required", headers={"WWW-Authenticate": "Bearer"})
