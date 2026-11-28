"""Registro local persistente de eventos urbanos de NEXUS."""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from app.schemas.events import EventCreate, EventStatus, UrbanEvent

logger = logging.getLogger("nexus.events")
DATA_DIR = Path(os.getenv("NEXUS_DATA_DIR", str(Path(__file__).resolve().parents[2] / "data")))
EVENTS_FILE = DATA_DIR / "events.json"
_EVENTS_LOCK = Lock()


def _read_events() -> list[UrbanEvent]:
    if not EVENTS_FILE.is_file():
        return []
    raw = EVENTS_FILE.read_text(encoding="utf-8")
    if not raw.strip():
        raise ValueError("events.json está vacío o dañado")
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("events.json debe contener una lista")
    return [UrbanEvent.model_validate(item) for item in data]


def _save_events(events: list[UrbanEvent]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = EVENTS_FILE.with_name(EVENTS_FILE.name + ".tmp")
    temporary.write_text(
        json.dumps([event.model_dump(mode="json") for event in events], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(EVENTS_FILE)


def list_events(status: EventStatus | None = None) -> list[UrbanEvent]:
    with _EVENTS_LOCK:
        events = _read_events()
    if status is not None:
        events = [event for event in events if event.status == status]
    return sorted(events, key=lambda event: event.created_at, reverse=True)


def get_event(event_id: UUID) -> UrbanEvent | None:
    with _EVENTS_LOCK:
        events = _read_events()
    return next((event for event in events if event.id == event_id), None)


def create_event(data: EventCreate) -> UrbanEvent:
    now = datetime.now(timezone.utc)
    event = UrbanEvent(
        **data.model_dump(), id=uuid4(), status=EventStatus.ACTIVE,
        created_at=now, updated_at=now,
    )
    with _EVENTS_LOCK:
        events = _read_events()
        events.append(event)
        _save_events(events)
    logger.info(
        "Evento creado | id=%s | category=%s | radius_m=%.1f",
        event.id, event.category.value, event.impact_radius_m,
    )
    return event


def resolve_event(event_id: UUID) -> UrbanEvent | None:
    with _EVENTS_LOCK:
        events = _read_events()
        for index, event in enumerate(events):
            if event.id != event_id:
                continue
            if event.status == EventStatus.RESOLVED:
                return event
            now = datetime.now(timezone.utc)
            updated = event.model_copy(update={
                "status": EventStatus.RESOLVED,
                "updated_at": now,
                "resolved_at": now,
            })
            events[index] = updated
            _save_events(events)
            logger.info("Evento resuelto | id=%s", event_id)
            return updated
    return None
