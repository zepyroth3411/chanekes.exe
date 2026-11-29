"""Versioned road-review policy; no model is allowed to weaken a mandatory action."""
from app.services.road_model_facts import osm_facts
from app.services.superintelligence import suggest

POLICY_VERSION = "road-review-v1"
LEVELS = {"low": 0, "medium": 1, "high": 2, "critical": 3}
ACTION_LEVELS = {"monitor": 0, "review_detour": 1, "review_access": 2}

def specialized_rules(analysis, context):
    decisions = suggest(analysis)
    recs = []
    life = context["lifecycle"]
    for item, original in zip(analysis["results"], decisions["recommendations"], strict=True):
        rec = dict(original)
        level = LEVELS.get(context["reported_severity"], 1)
        reasons = ["reported_severity"]
        if item["after"] is None:
            level = max(level, 2)
            reasons.append("no_route_after" if item["lost_connection"] else "preexisting_no_route")
        elif item["impact"] == "high":
            level = max(level, 2)
            reasons.append("high_weighted_cost_increase")
        elif item["impact"] == "medium":
            level = max(level, 1)
            reasons.append("medium_weighted_cost_increase")
        if item.get("road_context", {}).get("weak_bridge") and item["new_status"] != "normal":
            level = max(level, 2)
            reasons.append("structural_vulnerability")
        road = item.get("road_context", {})
        if item["new_status"] != "normal" and road.get("highway") in ("motorway","trunk","primary"):
            level = max(level, 1)
            reasons.append("major_road_review")
        tags = osm_facts(road.get("osm_attributes",{}))
        lanes = tags.get("lanes",{})
        if item["new_status"] != "normal" and lanes.get("coverage_complete") and not lanes.get("mixed_or_unparsed") and lanes.get("values")==[1]:
            level = max(level, 1)
            reasons.append("mapped_single_lane_review")
        if item.get("recovered_connection"):
            level = max(level, 1)
            reasons.append("hypothetical_recovery_verify_access")
            rec.update(action="review_access", note="Verificar el acceso recuperado en la simulacion; no confirma reapertura.")
        if not life["timeline_valid"] or life["freshness"] in ("stale", "unknown") or context["historical"]:
            level = max(level, 1)
            reasons.append("temporal_review")
        if context["observations_after_resolution"] or context["spatial_mismatch_count"]:
            level = max(level, 1)
            reasons.append("observation_conflict_review")
        if context["event_text_mentions"] or any(context["observation_text_mentions"].values()):
            reasons.append("unverified_mentions_review")
        if context["event_status"] == "resolved":
            reasons.append("resolution_not_physical_reopening")
        # Reported severity and conflicting mentions adjust review priority, not road states.
        rec.update(review_priority=next(k for k,v in LEVELS.items() if v == level),
                   policy_reasons=reasons, decision_source="rules", requires_review=True)
        recs.append(rec)
    return {**decisions, "recommendations": recs, "policy_version": POLICY_VERSION}

def eligible(item, rec, context):
    return (context["event_status"] == "active" and context["lifecycle"]["timeline_valid"]
            and context["lifecycle"]["freshness"] == "recent" and not context["historical"]
            and not context["observations_after_resolution"] and not context["spatial_mismatch_count"]
            and rec["review_priority"] != "critical"
            and item["after"] is not None and not item.get("lost_connection")
            and not item.get("recovered_connection") and item["impact"] in ("low", "medium"))
