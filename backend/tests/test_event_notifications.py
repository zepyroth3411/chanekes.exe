from datetime import datetime, timezone, timedelta
from uuid import uuid4
import pytest
from app.schemas.events import UrbanEvent
from app.services import event_notifications as service
from app.services.superintelligence import RoadEngine

NOW = datetime(2026, 11, 28, 20, tzinfo=timezone.utc)


def event(age=2, **extra):
    return UrbanEvent.model_validate({
        "id": str(uuid4()), "title": "Reporte de prueba",
        "category": "accident", "severity": "medium", "source": "simulation",
        "status": "active", "created_at": NOW-timedelta(minutes=age),
        "updated_at": NOW-timedelta(minutes=age),
        "location": {"latitude": 28.6, "longitude": -106.0, "segment_ids": ["x"]},
        **extra,
    })


def engine():
    return RoadEngine({"nodes": [{"id": "a"}, {"id": "b"}],
                       "edges": [{"u": "a", "v": "b", "segment_id": "x", "length_m": 10}]})


def test_core(monkeypatch):
    item = event()
    monkeypatch.setattr(service, "list_events", lambda: [item])
    monkeypatch.setattr(service, "get_engine", engine)
    monkeypatch.setattr(service, "get_affected_segment_ids", lambda *_: [])
    monkeypatch.delenv("NEXUS_GENERATOR_URL", raising=False)
    result = service.from_core(event_id=item.id)
    assert result["items"][0]["context"]["affected_segment_count"] == 1
    assert result["items"][0]["draft"]["source"] == "rules"
    assert result["delivery_allowed"] is False


def test_latest_first_and_limit(monkeypatch):
    monkeypatch.delenv("NEXUS_GENERATOR_URL", raising=False)
    old, new = event(8), event(1)
    result = service.previews([old.model_dump(mode="json"), new.model_dump(mode="json")],
                              engine=engine(), spatial=lambda *_: [], now=NOW, limit=1)
    assert result["recent_count"] == 2
    assert result["items"][0]["context"]["event_id"] == str(new.id)


def test_missing_event():
    with pytest.raises(LookupError):
        service.previews([], engine=engine(), spatial=lambda *_: [], now=NOW, event_id=uuid4())


def test_spatial_correlation(monkeypatch):
    monkeypatch.delenv("NEXUS_GENERATOR_URL", raising=False)
    a, b = event(), event(location={"latitude": 28.605, "longitude": -106.0}, impact_radius_m=500)
    result = service.previews([a.model_dump(mode="json"), b.model_dump(mode="json")],
                              engine=engine(), spatial=lambda *_: ["x"], now=NOW)
    assert all(len(item["context"]["related_event_ids"]) == 1 for item in result["items"])
