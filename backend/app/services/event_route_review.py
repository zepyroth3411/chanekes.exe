"""Evaluate explicit route hypotheses with event lifecycle context."""
from app.services.event_lifecycle import lifecycle, text_signals, normalized

def review(event, engine, spatial, *, now, changes, baseline, factor=2.0):
    life = lifecycle(event, now)
    signals = text_signals(event)
    loc = event["location"]
    ids = set(loc.get("segment_ids", [])) | set(spatial(
        loc["latitude"], loc["longitude"], event["impact_radius_m"]))
    known = ids.intersection(engine.segments)
    address = normalized(loc.get("address"))
    matches = []
    if address:
        for sid in sorted(known):
            name = normalized(engine.context.properties.get(sid, {}).get("name"))
            if name and name != "sin nombre" and " "+name+" " in " "+address+" ":
                matches.append(sid)
    if not set(changes).issubset(known):
        raise ValueError("Hypothesis outside event exposure")
    result = {"event_id": str(event["id"]), "lifecycle": life,
              "text_signals": signals, "address_candidate_ids": matches,
              "affected_count": len(known), "simulation": True,
              "persisted": False, "requires_review": True, "analysis": None}
    if not known:
        return {**result, "status": "insufficient_data"}
    if not life["timeline_valid"]:
        return {**result, "status": "review_timeline"}
    if not changes:
        return {**result, "status": "explicit_hypothesis_required"}
    if event["status"] == "resolved" and any(v != "normal" for v in changes.values()):
        return {**result, "status": "review_resolved_event"}
    if life["freshness"] == "stale":
        return {**result, "status": "refresh_event_before_evaluation"}
    analysis = engine.evaluate(changes, baseline, factor)
    return {**result, "status": "completed", "analysis": analysis,
            "limitations": ["Hypothetical weighted distance, not travel time",
                            "Resolution does not establish physical reopening",
                            "Text mentions and address matches are not verified evidence"]}
