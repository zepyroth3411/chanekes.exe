"""Bounded, non-authoritative event context for scenario review."""
from collections import Counter
from app.services.event_lifecycle import lifecycle, text_signals, stamp
from math import radians, sin, cos, asin, sqrt

def build_context(event, observations, now):
    life = lifecycle(event, now)
    counts = Counter()
    valid = []
    received_stamps = []
    mentions = Counter()
    seen = set()
    after_resolution = 0
    far = 0
    resolved = stamp(event.get("resolved_at"))
    location = event["location"]
    for item in observations:
        oid = item.get('observation_id')
        if oid is not None and oid in seen:
            continue
        if oid is not None:
            seen.add(oid)
        observed, received = stamp(item.get("observed_at")), stamp(item.get("received_at"))
        if not observed or not received or not observed <= received <= now:
            continue
        if item.get("data_mode") != "simulation" or item.get("verification_status") != "unverified":
            continue
        valid.append(observed)
        received_stamps.append(received)
        mentions.update(text_signals({'description': item.get('summary')})['mentions'].keys())
        counts[item["source_type"]] += 1
        after_resolution += int(resolved is not None and observed > resolved)
        pos = item.get("location")
        if pos:
            a, b = radians(location["latitude"]), radians(pos["latitude"])
            d = sin((a-b)/2)**2 + cos(a)*cos(b)*sin(radians(location["longitude"]-pos["longitude"])/2)**2
            far += int(12742000*asin(sqrt(min(1,max(0,d)))) > max(200,event["impact_radius_m"]))
    return {"lifecycle": life, "text_signals": text_signals(event),
            "source_counts": dict(counts), "observation_count": len(observations),
            "valid_observation_count": len(valid), "latest_observed_at": max(valid).isoformat() if valid else None,
            "observations_after_resolution": after_resolution, "spatial_mismatch_count": far,
            "latest_received_at": max(received_stamps).isoformat() if received_stamps else None,
            "minutes_since_latest_observation": round((now-max(valid)).total_seconds()/60, 2) if valid else None,
            "observation_text_mentions": dict(mentions),
            "verification_status": "unverified", "event_status": event["status"],
            "event_source": event["source"], "reported_severity": event["severity"],
            "category": event["category"]}
