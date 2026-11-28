import pytest
from fastapi import HTTPException
from app.services.operator_access import require_operator

def test_operator_access(monkeypatch):
    monkeypatch.delenv("NEXUS_OPERATOR_TOKEN", raising=False)
    with pytest.raises(HTTPException) as exc:
        require_operator(None)
    assert exc.value.status_code == 503
    monkeypatch.setenv("NEXUS_OPERATOR_TOKEN", "test-only")
    for value in (None, "Bearer wrong"):
        with pytest.raises(HTTPException) as exc:
            require_operator(value)
        assert exc.value.status_code == 401
    assert require_operator("Bearer test-only") is None
