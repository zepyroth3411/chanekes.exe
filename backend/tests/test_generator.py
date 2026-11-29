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


def test_structured_response(monkeypatch):
    import io
    import json
    from app.services import generator

    def opener(request, timeout):
        payload = json.loads(request.data)
        assert payload["model"] == "qwen3:1.7b"
        assert payload["think"] is False
        assert payload["format"]["required"] == ["summary"]
        assert payload["options"]["num_thread"] == 4
        assert payload["options"]["num_ctx"] == 4096
        assert payload["keep_alive"] == "30m"
        assert timeout == 30
        return io.BytesIO(json.dumps({
            "done": True, "model": generator.MODEL,
            "response": json.dumps({"summary": "Escenario simulado."})
        }).encode())

    monkeypatch.setattr(generator, "urlopen", opener)
    assert generator.generate({}, "http://localhost:11434/api/generate") == "Escenario simulado."


def test_reject_invalid_structure(monkeypatch):
    import io
    import json
    import pytest
    from app.services import generator

    for value in ("not json", "{}", '{"summary": 123}', '{"summary":"ok","extra":true}'):
        monkeypatch.setattr(generator, "urlopen", lambda *a, **k: io.BytesIO(json.dumps({
            "done": True, "model": generator.MODEL, "response": value
        }).encode()))
        with pytest.raises(ValueError):
            generator.generate({}, "http://localhost:11434/api/generate")


def test_truncated_response(monkeypatch):
    import io
    import json
    from app.services import generator

    monkeypatch.setenv("NEXUS_GENERATOR_URL", "http://localhost:11434/api/generate")
    monkeypatch.setattr(generator, "urlopen", lambda *a, **k: io.BytesIO(json.dumps({
        "done": True, "done_reason": "length", "model": generator.MODEL,
        "response": '{"summary":"Escenario simulado."}'
    }).encode()))
    assert report(*sample())["source"] == "rules"
