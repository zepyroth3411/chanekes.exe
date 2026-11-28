"""Consulta read-only de candidatos de impacto para NEXUS Intelligence."""
from __future__ import annotations
import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Depends
from app.services.operator_access import require_operator
from starlette.concurrency import run_in_threadpool

from app.schemas.impact_adapter import EventImpactPreparation
from app.services.impact_adapter import prepare_event_impact

router = APIRouter(prefix="/events", tags=["Event Impact Adapter"], dependencies=[Depends(require_operator)])
logger = logging.getLogger("nexus.impact_adapter")


@router.get("/{event_id}/scenario-candidates", response_model=EventImpactPreparation)
async def event_scenario_candidates(
    event_id: UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    """Only reads an event and the master graph; does not invoke a model or mutate roads."""
    try:
        result = await run_in_threadpool(prepare_event_impact, event_id, limit, offset)
    except (OSError, ValueError, KeyError, TypeError):
        logger.exception("No se pudo preparar el impacto del evento")
        raise HTTPException(503, detail="No fue posible preparar los segmentos para evaluación")
    if result is None:
        raise HTTPException(404, detail="El incidente no existe")
    return result
