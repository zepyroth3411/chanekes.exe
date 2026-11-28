from app.services.decision import enrich

def scenario(impact="low", route=True):
    result = {"results": [{"impact": impact, "after": {} if route else None}]}
    baseline = {"mode": "rules", "model": None, "recommendations": [{"action": "monitor", "note": "base"}]}
    return result, baseline

def test_disabled(monkeypatch):
    monkeypatch.delenv("NEXUS_DECISION_URL", raising=False)
    result, baseline = scenario()
    assert enrich(result, baseline) == baseline

def test_model(monkeypatch):
    monkeypatch.setenv("NEXUS_ENABLE_EXPERIMENTAL_DECISION", "true")
    monkeypatch.setenv("NEXUS_DECISION_URL", "http://localhost:11435/api/decide")
    result, baseline = scenario()
    output = enrich(result, baseline, lambda *_: ("review_detour", 0.9))
    assert output["mode"] == "hybrid"
    assert output["recommendations"][0]["action"] == "review_detour"
    assert baseline["recommendations"][0]["action"] == "monitor"

def test_error(monkeypatch):
    monkeypatch.setenv("NEXUS_ENABLE_EXPERIMENTAL_DECISION", "true")
    monkeypatch.setenv("NEXUS_DECISION_URL", "http://localhost:11435/api/decide")
    result, baseline = scenario()
    def broken(*args):
        raise OSError("offline")
    assert enrich(result, baseline, broken)["mode"] == "rules"

def test_guard(monkeypatch):
    monkeypatch.setenv("NEXUS_ENABLE_EXPERIMENTAL_DECISION", "true")
    monkeypatch.setenv("NEXUS_DECISION_URL", "http://localhost:11435/api/decide")
    for impact, route in [("high", True), ("low", False), ("medium", True)]:
        result, baseline = scenario(impact, route)
        assert enrich(result, baseline, lambda *_: ("monitor", 0.99))["mode"] == "rules"

def test_score(monkeypatch):
    monkeypatch.setenv("NEXUS_ENABLE_EXPERIMENTAL_DECISION", "true")
    monkeypatch.setenv("NEXUS_DECISION_URL", "http://localhost:11435/api/decide")
    result, baseline = scenario()
    assert enrich(result, baseline, lambda *_: ("review_detour", 0.2))["mode"] == "rules"


def test_busy_provider_preserves_rules(monkeypatch):
    from app.services.decision import SLOT
    monkeypatch.setenv("NEXUS_ENABLE_EXPERIMENTAL_DECISION", "true")
    monkeypatch.setenv("NEXUS_DECISION_URL", "http://localhost:11435/api/decide")
    result, baseline = scenario()
    assert SLOT.acquire(blocking=False)
    try:
        def unexpected(*args):
            raise AssertionError("Busy provider must not be called")
        assert enrich(result, baseline, unexpected)["mode"] == "rules"
    finally:
        SLOT.release()
