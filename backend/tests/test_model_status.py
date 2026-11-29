import io
import json
import pytest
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


@pytest.fixture
def operator_client(monkeypatch):
    monkeypatch.setenv("NEXUS_OPERATOR_TOKEN", "test-only")
    return TestClient(app, headers={"Authorization": "Bearer test-only"})


@pytest.mark.parametrize("method,path", [
    ("GET", "/superintelligence/models"),
    ("POST", "/superintelligence/models/probe"),
])
def test_operator_required(monkeypatch, method, path):
    client = TestClient(app)
    monkeypatch.delenv("NEXUS_OPERATOR_TOKEN", raising=False)
    assert client.request(method, path).status_code == 503
    monkeypatch.setenv("NEXUS_OPERATOR_TOKEN", "test-only")
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_http(monkeypatch, operator_client):
    monkeypatch.delenv("NEXUS_GENERATOR_URL", raising=False)
    monkeypatch.delenv("NEXUS_DECISION_URL", raising=False)
    response = operator_client.get("/superintelligence/models")
    assert response.status_code == 200
    assert response.json()["decision"]["status"] == "not_configured"
    assert response.json()["generator"]["status"] == "not_configured"
    assert response.json()["fallback"] == "rules"


def test_probe(monkeypatch, operator_client):
    from app.services import decision, generator
    monkeypatch.setenv("NEXUS_ENABLE_EXPERIMENTAL_DECISION", "true")
    monkeypatch.setenv("NEXUS_DECISION_URL", "http://localhost:11435/api/decide")
    monkeypatch.setenv("NEXUS_GENERATOR_URL", "http://localhost:11434/api/generate")
    monkeypatch.setattr(decision, "choose", lambda *args: ("monitor", 0.9))
    monkeypatch.setattr(generator, "generate", lambda *args: "Escenario simulado.")
    response = operator_client.post("/superintelligence/models/probe")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["decision"]["inference_verified"] is True
    assert result["generator"]["inference_verified"] is True
    assert result["persisted"] is False


def test_probe_offline(monkeypatch, operator_client):
    from app.services import generator
    monkeypatch.delenv("NEXUS_DECISION_URL", raising=False)
    monkeypatch.setenv("NEXUS_GENERATOR_URL", "http://localhost:11434/api/generate")
    def broken(*args):
        raise OSError("offline")
    monkeypatch.setattr(generator, "generate", broken)
    response = operator_client.post("/superintelligence/models/probe")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["decision"]["status"] == "not_configured"
    assert result["generator"]["status"] == "error"
    assert result["generator"]["inference_verified"] is False


def test_experimental_disabled(monkeypatch, operator_client):
    monkeypatch.setenv("NEXUS_DECISION_URL", "http://localhost:11435/api/decide")
    monkeypatch.delenv("NEXUS_ENABLE_EXPERIMENTAL_DECISION", raising=False)
    monkeypatch.delenv("NEXUS_GENERATOR_URL", raising=False)
    response = operator_client.post("/superintelligence/models/probe")
    assert response.status_code == 200
    assert response.json()["decision"]["reason"] == "experimental_disabled"
