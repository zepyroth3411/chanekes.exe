from datetime import datetime, timezone, timedelta
from app.services.superintelligence import RoadEngine
from app.services.notification_context import context, recent_events
from app.services.notification_generator import draft
from app.services.notification_policy import policy
import pytest

NOW = datetime(2026, 11, 28, 20, tzinfo=timezone.utc)

def event(id="a", age=3, **extra):
    return {"id": id, "category": "accident", "severity": "low",
            "source": "simulation", "status": "active",
            "created_at": (NOW-timedelta(minutes=age)).isoformat(),
            "location": {"latitude": 28.6, "longitude": -106.0, "segment_ids": ["x"]},
            "impact_radius_m": 0, **extra}

def engine():
    return RoadEngine({"nodes": [{"id": "a"}, {"id": "b"}],
                       "edges": [{"u": "a", "v": "b", "segment_id": "x", "length_m": 10}]})

def facts():
    return context(event(), engine(), lambda *_: [], [event("b")])

def test_recent():
    assert [e["id"] for e in recent_events([event(), event("b", 20), event("c", -1), event("d", status="resolved")], NOW)] == ["a"]

def test_overlay():
    result = facts()
    assert result["affected_segment_count"] == 1
    assert result["structural_bridge_count"] == 1
    assert result["related_event_ids"] == ["b"]
    assert result["persisted"] is False
    assert policy(result)["review_priority"] == "high"

def test_fallback(monkeypatch):
    monkeypatch.delenv("NEXUS_GENERATOR_URL", raising=False)
    result = draft(facts())
    assert result["body"].startswith("SIMULACION:")
    assert result["source"] == "rules"
    assert result["delivery_allowed"] is False

def test_model(monkeypatch):
    monkeypatch.setenv("NEXUS_GENERATOR_URL", "http://localhost:11434/api/generate")
    def runner(data, endpoint):
        assert "event_id" not in data
        assert data["related_reports"] == 1
        return "Consulta el mapa."
    result = draft(facts(), runner=runner)
    assert result["source"] == "qwen"
    assert result["requires_review"]
    assert not result["delivery_allowed"]

def test_invalid_model(monkeypatch):
    monkeypatch.setenv("NEXUS_GENERATOR_URL", "http://localhost:11434/api/generate")
    assert draft(facts(), runner=lambda *_: "<think>")["source"] == "rules"

def test_resolved_guard():
    with pytest.raises(ValueError):
        draft(facts(), "resolved")
