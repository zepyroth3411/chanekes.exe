"""Read-only notification previews from validated Core events."""
from datetime import datetime, timezone
from app.services.events import list_events
from app.services.spatial_impact import get_affected_segment_ids
from app.services.superintelligence import get_engine
from app.services.notification_context import context, recent_events
from app.services.notification_generator import draft


def previews(events, *, engine, spatial, now, minutes=15, event_id=None,
             kind="incident_alert", limit=5, render=draft):
    if not 1 <= limit <= 10:
        raise ValueError("Invalid preview limit")
    recent = recent_events(events, now, minutes)
    if event_id is not None:
        selected = [e for e in events if str(e["id"]) == str(event_id)]
        if len(selected) != 1:
            raise LookupError("Event not found or duplicate ID")
    else:
        if kind in ("receipt", "resolved"):
            raise ValueError("Select an individual event")
        selected = recent[:limit]
    cache = {}

    def lookup(lat, lon, radius):
        key = (lat, lon, radius)
        if key not in cache:
            cache[key] = spatial(*key)
        return cache[key]

    results = []
    for event in selected:
        facts = context(event, engine, lookup, recent, now=now)
        results.append({"context": facts, "draft": render(facts, kind)})
    return {"items": results, "recent_count": len(recent),
            "window_minutes": minutes, "delivery_allowed": False}


def from_core(*, minutes=15, event_id=None, kind="incident_alert", limit=5):
    events = [event.model_dump(mode="json") for event in list_events()]
    return previews(events, engine=get_engine(), spatial=get_affected_segment_ids,
                    now=datetime.now(timezone.utc), minutes=minutes,
                    event_id=event_id, kind=kind, limit=limit)
