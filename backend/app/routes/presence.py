"""Presencia ligera de navegadores activos: no requiere cuentas ni DB.

Una sesión se identifica por un UUID generado en el navegador. La ventana de
actividad es de 60 s; es un contador aproximado de navegadores, no personas.
"""
from __future__ import annotations

import time
from threading import Lock
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/presence", tags=["Visitor Presence"])
TTL_SECONDS = 60.0
_LOCK = Lock()
_ACTIVE: dict[UUID, float] = {}


class Heartbeat(BaseModel):
    visitor_id: UUID


class PresenceSummary(BaseModel):
    online: int
    window_seconds: int = 60


def _prune(now: float) -> None:
    expired = [visitor_id for visitor_id, last in _ACTIVE.items() if now - last > TTL_SECONDS]
    for visitor_id in expired:
        _ACTIVE.pop(visitor_id, None)


def _current_count(visitor_id: UUID | None = None) -> int:
    now = time.monotonic()
    with _LOCK:
        _prune(now)
        if visitor_id is not None:
            _ACTIVE[visitor_id] = now
        return len(_ACTIVE)


@router.post("", response_model=PresenceSummary)
def heartbeat(data: Heartbeat):
    return PresenceSummary(online=_current_count(data.visitor_id))


@router.get("", response_model=PresenceSummary)
def read_presence():
    return PresenceSummary(online=_current_count())
