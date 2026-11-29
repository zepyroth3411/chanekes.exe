"""Read-only event overlay on the static road graph."""
from datetime import datetime, timezone, timedelta
from collections import Counter
from math import radians, sin, cos, asin, sqrt
from app.services.event_lifecycle import lifecycle, text_signals, stamp

LEVELS = {"low": 0, "medium": 1, "high": 2, "critical": 3}
CATEGORIES = {"accident", "flood", "roadwork", "protest", "fire", "weather", "other"}


def recent_events(events, now, minutes=15):
    if not 1 <= minutes <= 60 or now.utcoffset() is None:
        raise ValueError("Invalid window")
    unique = {}
    for event in events:
        life = lifecycle(event, now)
        updated = stamp(life["updated_at"])
        if event["status"] == "active" and life["timeline_valid"] and now - timedelta(minutes=minutes) <= updated <= now:
            unique[str(event["id"])] = event
    return sorted(unique.values(), key=lambda e: (stamp(e.get("updated_at") or e["created_at"]), str(e["id"])), reverse=True)


def distance(a, b):
    lat1, lat2 = radians(a["latitude"]), radians(b["latitude"])
    dlat = lat2 - lat1
    dlon = radians(b["longitude"] - a["longitude"])
    h = sin(dlat / 2)**2 + cos(lat1)*cos(lat2)*sin(dlon / 2)**2
    return 12742000 * asin(sqrt(min(1, max(0, h))))


def context(event, engine, spatial, recent=(), now=None):
    category, severity, status = event["category"], event["severity"], event["status"]
    if category not in CATEGORIES or severity not in LEVELS or status not in ("active", "resolved"):
        raise ValueError("Invalid event classification")
    location = event["location"]
    def linked(item):
        loc = item["location"]
        return set(loc.get("segment_ids", [])) | set(spatial(
            loc["latitude"], loc["longitude"], item["impact_radius_m"]))
    ids = linked(event)
    known = sorted(ids.intersection(engine.segments))
    vulnerable = set()
    types = Counter()
    for sid in known:
        u, v, _, _ = engine.segments[sid][0]
        props = engine.context.describe(sid, u, v)
        if any(engine.context.describe(sid, a, b)["weak_bridge"] for a, b, _, _ in engine.segments[sid]):
            vulnerable.add(sid)
        if props["highway"]:
            types[str(props["highway"])] += 1
    related = []
    for other in recent:
        if str(other["id"]) == str(event["id"]) or other["status"] != "active":
            continue
        if other["category"] != category or other["source"] != event["source"]:
            continue
        if distance(location, other["location"]) <= 200 or set(known).intersection(linked(other)):
            related.append(str(other["id"]))
    return {"event_id": str(event["id"]), "category": category,
            "reported_severity": severity, "status": status,
            "source": event["source"], "affected_segment_count": len(known),
            "unknown_segment_count": len(ids) - len(known),
            "structural_bridge_count": len(vulnerable),
            "road_types": dict(types), "related_event_ids": sorted(set(related)),
            "lifecycle": lifecycle(event, now or datetime.now(timezone.utc)),
            "text_signals": text_signals(event),
            "scope": "spatial_exposure_not_observed_closure",
            "persisted": False}
