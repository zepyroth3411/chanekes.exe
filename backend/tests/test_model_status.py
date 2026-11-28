import io
import json
from fastapi.testclient import TestClient
from app.services.model_status import generator_status
from app.main import app


def test_disabled():
    assert generator_status(None)["status"] == "not_configured"


def test_inventory():
    def opener(url, timeout):
        assert url == "http://localhost:11434/api/tags"
        assert timeout == 2
        return io.BytesIO(json.dumps({"models": [{"name": "qwen3:1.7b"}]}).encode())
    result = generator_status("http://localhost:11434/api/generate", opener)
    assert result["status"] == "installed"
    assert result["inference_verified"] is False


def test_missing_model():
    result = generator_status("http://localhost:11434/api/generate",
                              lambda *a, **k: io.BytesIO(b'{"models": []}'))
    assert result["status"] == "not_installed"


def test_offline():
    def opener(*a, **k):
        raise OSError("offline")
    assert generator_status("http://localhost:11434/api/generate", opener)["status"] == "unreachable"


def test_http(monkeypatch):
    monkeypatch.delenv("NEXUS_GENERATOR_URL", raising=False)
    monkeypatch.delenv("NEXUS_DECISION_URL", raising=False)
    response = TestClient(app).get("/superintelligence/models")
    assert response.status_code == 200
    assert response.json()["decision"]["status"] == "not_configured"
    assert response.json()["generator"]["status"] == "not_configured"
    assert response.json()["fallback"] == "rules"
