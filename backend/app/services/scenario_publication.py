"""Explicit operator publication of bounded, computed scenario previews."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from threading import Lock
from time import monotonic
from uuid import UUID
from app.services.events import DATA_DIR, get_event

FILE = DATA_DIR / "published_scenarios.json"
LOCK = Lock()
PENDING = {}
MAX_PUBLISHED = 20
MAX_PENDING = 30
TTL = 900


def remember(result):
    geometry = result.get("map_geometry")
    if not geometry or not geometry["features"]:
        return
    try:
        scenario_id = str(UUID(result["scenario_id"]))
    except (ValueError, TypeError):
        return
    paths = [row["after"]["segment_ids"] for row in result["analysis"]["results"]
             if row["after"] and 0 < len(row["after"]["segment_ids"]) <= 120]
    preview = {
        "event_id": result["event_id"], "scenario_id": scenario_id,
        "event_revision": result["event_revision"],
        "geometry": geometry, "paths": paths[:20], "metrics": result["metrics"],
        "source": result["report"]["focus_source"],
        "verified": result["model_execution"]["generator"]["inference_verified"],
        "historical": bool(result["event_context"].get("historical")),
        "priority": result["notification"]["review_priority"],
        "actions": sorted({r["action"] for r in result["recommendations"]}),
        "simulation": True,
    }
    if len(json.dumps(preview, separators=(",", ":"))) > 48000:
        return
    with LOCK:
        now = monotonic()
        for key, (stamp, _) in list(PENDING.items()):
            if now - stamp > TTL:
                del PENDING[key]
        PENDING[(preview["event_id"], scenario_id)] = (now, deepcopy(preview))
        while len(PENDING) > MAX_PENDING:
            del PENDING[next(iter(PENDING))]


def _read():
    if not FILE.exists():
        return {}
    data = json.loads(FILE.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid publication store")
    return data


def _write(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(FILE)


def publish(event_id, scenario_id):
    event = get_event(event_id)
    if event is None:
        raise ValueError("Incidente inexistente")
    with LOCK:
        pending = PENDING.get((str(event_id), str(scenario_id)))
        if pending is None or monotonic() - pending[0] > TTL:
            raise ValueError("Evaluación expirada o no disponible; vuelve a evaluar")
        item = deepcopy(pending[1])
        if item["event_revision"] != event.updated_at.isoformat():
            raise ValueError("El incidente cambió; vuelve a evaluar")
        item["title"] = event.title
        item["published_at"] = datetime.now(timezone.utc).isoformat()
        data = _read()
        if str(event_id) not in data and len(data) >= MAX_PUBLISHED:
            raise ValueError("Límite de escenarios publicados; retira uno primero")
        data[str(event_id)] = item
        _write(data)
        return item


def withdraw(event_id):
    with LOCK:
        data = _read()
        removed = data.pop(str(event_id), None) is not None
        if removed:
            _write(data)
        return removed


def list_published():
    with LOCK:
        return sorted(_read().values(), key=lambda x: x["published_at"], reverse=True)
