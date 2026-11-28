"""Allowlisted, bounded projection of the Core evaluation context."""
from math import isfinite
from app.services.event_lifecycle import stamp

SOURCES = ("camera", "sensor", "citizen", "news")
MENTIONS = ("closure_mention", "partial_obstruction_mention", "reopening_mention", "congestion_mention")
FLAGS = ("observations_after_resolution", "observation_spatial_mismatch",
         "observation_context_truncated", "stale_event_historical_only",
         "unverified_text_requires_review")
SEVERITIES = ("low", "medium", "high", "critical")

def enum(value, choices):
    return value if isinstance(value, str) and value in choices else "unknown"

def count(value):
    return min(value, 1000000) if type(value) is int and value >= 0 else 0

def minutes(value):
    return round(min(value, 1e9), 2) if type(value) in (int, float) and isfinite(value) and value >= 0 else None

def timestamp(value):
    parsed = stamp(value)
    return parsed.isoformat() if parsed else None

def project(context):
    life = context.get("lifecycle") or {}
    text = context.get("text_signals") or {}
    mentions = text.get("mentions") or {}
    sources = context.get("source_counts") or {}
    observed_mentions = context.get("observation_text_mentions") or {}
    return {
        "category": enum(context.get("category"), ("accident","flood","roadwork","protest","fire","weather","other")),
        "reported_severity": enum(context.get("reported_severity"), SEVERITIES),
        "event_status": enum(context.get("event_status"), ("active","resolved")),
        "event_source": enum(context.get("event_source"), ("manual","simulation","external")),
        "historical": context.get("historical") is True,
        "verification_status": "unverified",
        "lifecycle": {
            **{k: timestamp(life.get(k)) for k in ("created_at","updated_at","resolved_at")},
            **{k: minutes(life.get(k)) for k in ("age_minutes","minutes_since_update","minutes_since_resolution","duration_minutes")},
            "freshness": enum(life.get("freshness"), ("recent","stale","resolved")),
            "timeline_valid": life.get("timeline_valid") is True,
        },
        "source_counts": {k: count(sources.get(k)) for k in SOURCES},
        **{k: count(context.get(k)) for k in ("observation_count","valid_observation_count","observations_omitted","observations_after_resolution","spatial_mismatch_count")},
        "latest_observed_at": timestamp(context.get("latest_observed_at")),
        "latest_received_at": timestamp(context.get("latest_received_at")),
        "minutes_since_latest_observation": minutes(context.get("minutes_since_latest_observation")),
        "event_text_mentions": [k for k in MENTIONS if k in mentions],
        "observation_text_mentions": {k: count(observed_mentions.get(k)) for k in MENTIONS},
        "address_match_count": len(context.get("address_candidate_ids") or []) if isinstance(context.get("address_candidate_ids"), list) else 0,
        "review_flags": [k for k in FLAGS if k in (context.get("review_flags") or [])],
        "interpretation": "Unverified mentions; no observed closure or traffic measurement.",
    }
