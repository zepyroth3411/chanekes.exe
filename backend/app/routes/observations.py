"""Consultas y pruebas de observaciones simuladas para NEXUS Intelligence."""
from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Depends
from app.services.operator_access import require_operator
from datetime import datetime, timezone
from starlette.concurrency import run_in_threadpool

from app.schemas.observations import EventObservation, ObservationCreate
from app.services.observations import create_for_event, list_for_event

router = APIRouter(prefix="/events", tags=["Simulated Observations"], dependencies=[Depends(require_operator)])
logger = logging.getLogger("nexus.observations")


@router.get("/{event_id}/observations", response_model=list[EventObservation])
async def list_event_observations(event_id: UUID, limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0)):
    try:
        result = await run_in_threadpool(list_for_event, event_id)
    except (OSError, ValueError):
        logger.exception("No se pudieron leer las observaciones")
        raise HTTPException(500, detail="No se pudieron consultar las observaciones")
    if result is None:
        raise HTTPException(404, detail="El incidente no existe")
    return result[offset:offset + limit]


@router.post("/{event_id}/observations", response_model=EventObservation, status_code=201)
async def register_simulated_observation(event_id: UUID, data: ObservationCreate):
    """Internal Core endpoint; the public Next proxy must keep this write blocked."""
    if data.observed_at > datetime.now(timezone.utc):
        raise HTTPException(422, detail="observed_at must not be in the future")
    try:
        result = await run_in_threadpool(create_for_event, event_id, data)
    except (OSError, ValueError):
        logger.exception("No se pudo guardar la observación")
        raise HTTPException(500, detail="No se pudo registrar la observación")
    if result is None:
        raise HTTPException(404, detail="El incidente no existe")
    return result
