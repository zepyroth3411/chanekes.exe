from app.services.generator import report


def sample():
    return (
        {"results": [{"lost_connection": True, "after": None, "impact": "high"}]},
        {"recommendations": [{"action": "review_access"}]},
    )


def test_disabled(monkeypatch):
    monkeypatch.delenv("NEXUS_GENERATOR_URL", raising=False)
    result = report(*sample())
    assert result["source"] == "rules"
    assert "1 conexiones perdidas" in result["summary"]


def test_model(monkeypatch):
    monkeypatch.setenv("NEXUS_GENERATOR_URL", "http://localhost:11434/api/generate")
    def runner(facts, endpoint):
        assert facts["lost_connections"] == 1
        assert facts["actions"] == ["review_access"]
        return "Escenario simulado. Revisar conectividad."
    result = report(*sample(), runner=runner)
    assert result["source"] == "qwen"
    assert result["requires_review"] is True


def test_offline(monkeypatch):
    monkeypatch.setenv("NEXUS_GENERATOR_URL", "http://localhost:11434/api/generate")
    def runner(*args):
        raise OSError("offline")
    assert report(*sample(), runner=runner)["source"] == "rules"


def test_invalid(monkeypatch):
    monkeypatch.setenv("NEXUS_GENERATOR_URL", "http://localhost:11434/api/generate")
    for value in ("", "x" * 1501, "<think>text"):
        assert report(*sample(), runner=lambda *_: value)["source"] == "rules"
