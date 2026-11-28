from datetime import datetime, timezone, timedelta
from app.services.event_lifecycle import lifecycle, text_signals
from app.services.event_route_review import review
from app.services.notification_context import recent_events
from app.services.superintelligence import RoadEngine

NOW = datetime(2026, 11, 28, 20, tzinfo=timezone.utc)

def event(**extra):
    return {"id": "a", "status": "active", "created_at": NOW-timedelta(minutes=120),
            "updated_at": NOW-timedelta(minutes=5), "title": "Accidente",
            "description": "No hay cierre total; un carril libre",
            "location": {"latitude": 28.6, "longitude": -106, "segment_ids": ["x"]},
            "impact_radius_m": 0, **extra}

def engine():
    return RoadEngine({"nodes": [{"id": "a"}, {"id": "b"}],
                       "edges": [{"u": "a", "v": "b", "segment_id": "x", "length_m": 10}]})

def run(item, changes, baseline=None):
    return review(item, engine(), lambda *_: [], now=NOW,
                  changes=changes, baseline=baseline or {})

def test_recent_update():
    assert recent_events([event()], NOW) == [event()]
    assert lifecycle(event(), NOW)["age_minutes"] == 120
    assert lifecycle(event(), NOW)["minutes_since_update"] == 5
    assert run(event(), {"x": "blocked"})["status"] == "completed"

def test_stale():
    assert run(event(updated_at=NOW-timedelta(minutes=90)), {"x": "blocked"})["status"] == "refresh_event_before_evaluation"

def test_resolved():
    item = event(status="resolved", resolved_at=NOW-timedelta(minutes=10))
    assert run(item, {"x": "blocked"})["status"] == "review_resolved_event"
    result = run(item, {"x": "normal"}, {"x": "blocked"})
    assert result["analysis"]["results"][0]["recovered_connection"]
    assert result["persisted"] is False

def test_invalid_dates():
    assert run(event(updated_at=NOW+timedelta(minutes=1)), {"x": "blocked"})["status"] == "review_timeline"

def test_mentions_not_states():
    assert "closure_mention" in text_signals(event())["mentions"]
    assert run(event(), {})["status"] == "explicit_hypothesis_required"
