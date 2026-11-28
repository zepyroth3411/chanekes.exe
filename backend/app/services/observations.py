"""Persistencia local de observaciones simuladas; independiente de events.json."""
from __future__ import annotations

import json
import os
from pathlib import Path
from threading import Lock
from uuid import UUID

from app.schemas.observations import EventObservation, ObservationCreate
from app.services.events import get_event

DATA_DIR = Path(os.getenv("NEXUS_DATA_DIR", str(Path(__file__).resolve().parents[2] / "data")))
OBSERVATIONS_FILE = DATA_DIR / "observations.json"
_OBSERVATIONS_LOCK = Lock()


def _read() -> list[EventObservation]:
    if not OBSERVATIONS_FILE.is_file():
        return []
    raw = OBSERVATIONS_FILE.read_text(encoding="utf-8")
    if not raw.strip():
        raise ValueError("observations.json está vacío o dañado")
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("observations.json debe ser una lista")
    return [EventObservation.model_validate(item) for item in data]


def _save(observations: list[EventObservation]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = OBSERVATIONS_FILE.with_name(OBSERVATIONS_FILE.name + ".tmp")
    tmp.write_text(
        json.dumps([item.model_dump(mode="json") for item in observations],
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp.replace(OBSERVATIONS_FILE)


def list_for_event(event_id: UUID) -> list[EventObservation] | None:
    if get_event(event_id) is None:
        return None
    with _OBSERVATIONS_LOCK:
        items = [item for item in _read() if item.event_id == event_id]
    return sorted(items, key=lambda item: (item.observed_at, str(item.observation_id)))


def create_for_event(event_id: UUID, data: ObservationCreate) -> EventObservation | None:
    if get_event(event_id) is None:
        return None
    item = EventObservation(**data.model_dump(), event_id=event_id)
    with _OBSERVATIONS_LOCK:
        observations = _read()
        for existing in observations:
            if existing.event_id == event_id and all(
                getattr(existing, key) == getattr(data, key)
                for key in ObservationCreate.model_fields
            ):
                return existing
        observations.append(item)
        _save(observations)
    return item
