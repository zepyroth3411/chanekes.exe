"""Event lifecycle and non-authoritative text cues for route review."""
from datetime import datetime
import re
import unicodedata


def stamp(value):
    if value is None:
        return None
    try:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return result if result.utcoffset() is not None else None
    except (ValueError, TypeError):
        return None


def lifecycle(event, now, freshness_minutes=60):
    if now.utcoffset() is None or not 1 <= freshness_minutes <= 1440:
        raise ValueError("Invalid reference time or freshness window")
    created = stamp(event.get("created_at"))
    updated = stamp(event.get("updated_at")) if event.get("updated_at") is not None else created
    resolved = stamp(event.get("resolved_at"))
    active = event["status"] == "active"
    valid = bool(created and updated and created <= updated <= now and
                 (resolved is None if active else resolved is not None and created <= resolved <= updated))
    def age(value):
        return round((now-value).total_seconds()/60, 2) if value and value <= now else None
    freshness = ("unknown" if not valid else
                 "resolved" if not active else
                 "stale" if (now-updated).total_seconds() > freshness_minutes*60 else "recent")
    return {"created_at": created.isoformat() if created else None,
            "updated_at": updated.isoformat() if updated else None,
            "resolved_at": resolved.isoformat() if resolved else None,
            "age_minutes": age(created), "minutes_since_update": age(updated),
            "minutes_since_resolution": age(resolved),
            "duration_minutes": round(((now if active else resolved)-created).total_seconds()/60, 2) if valid else None,
            "freshness": freshness, "timeline_valid": valid,
            "freshness_minutes": freshness_minutes}


def normalized(text):
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()))


def text_signals(event):
    """Keyword mentions only, including negated mentions; never assertions."""
    title = normalized(event.get("title"))
    description = normalized(event.get("description"))
    phrases = {"closure_mention": ("cierre", "cerrado", "bloqueo", "bloqueada"),
               "partial_obstruction_mention": ("carril", "parcial", "obstruccion"),
               "reopening_mention": ("reapertura", "reabierto", "liberado"),
               "congestion_mention": ("congestion", "trafico", "fila")}
    return {"mentions": {key: [field for field, text in (("title", title), ("description", description))
                                if any(" "+p+" " in " "+text+" " for p in values)]
                         for key, values in phrases.items()
                         if any(" "+p+" " in " "+text+" " for p in values for text in (title, description))},
            "title_present": bool(title), "description_present": bool(description),
            "address_present": bool(normalized(event.get("location", {}).get("address"))),
            "interpretation": "unverified_keyword_mentions_not_road_states"}
