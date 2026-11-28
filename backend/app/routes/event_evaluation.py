"""Opt-in analysis by event ID, isolated from public writes and state mutation."""
from __future__ import annotations
import logging
from uuid import UUID

from fastapi import APIRouter, HTTPException
from starlette.concurrency import run_in_threadpool

from app.services.event_evaluation import EventEvaluationRequest, EventOutsideScope, evaluate_event
from app.services.superintelligence import UnknownSegment

router = APIRouter(prefix="/events", tags=["Event Scenario Evaluation"])
logger = logging.getLogger("nexus.event_evaluation")


@router.post("/{event_id}/evaluate")
async def evaluate_incident(event_id: UUID, request: EventEvaluationRequest):
    """Private-only HTTP write-method, semantically read-only; proxy must block public access."""
    try:
        output = await run_in_threadpool(evaluate_event, event_id, request)
    except (EventOutsideScope, UnknownSegment) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (OSError, ValueError, KeyError, TypeError):
        logger.exception("Error al evaluar un escenario vial")
        raise HTTPException(status_code=503, detail="No fue posible evaluar el escenario")
    if output is None:
        raise HTTPException(status_code=404, detail="El incidente no existe")
    return output
