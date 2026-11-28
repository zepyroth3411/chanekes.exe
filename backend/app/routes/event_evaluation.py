"""Opt-in analysis by event ID, isolated from public writes and state mutation."""
from __future__ import annotations
import logging
from threading import BoundedSemaphore
from uuid import UUID

from fastapi import APIRouter, HTTPException, Depends
from app.services.operator_access import require_operator
from starlette.concurrency import run_in_threadpool

from app.services.event_evaluation import EventEvaluationRequest, EventOutsideScope, InsufficientData, EventReviewRequired, evaluate_event
from app.schemas.event_evaluation import EventEvaluationResponse
from app.services.superintelligence import UnknownSegment, EvaluationBudgetExceeded

router = APIRouter(prefix="/events", tags=["Event Scenario Evaluation"], dependencies=[Depends(require_operator)])
logger = logging.getLogger("nexus.event_evaluation")
_SLOT = BoundedSemaphore(1)


def _bounded_evaluate(event_id, request):
    if not _SLOT.acquire(blocking=False):
        raise HTTPException(429, detail="Evaluation capacity exceeded")
    try:
        return evaluate_event(event_id, request)
    finally:
        _SLOT.release()


@router.post("/{event_id}/evaluate", response_model=EventEvaluationResponse)
async def evaluate_incident(event_id: UUID, request: EventEvaluationRequest):
    """Private-only HTTP write-method, semantically read-only; proxy must block public access."""
    try:
        output = await run_in_threadpool(_bounded_evaluate, event_id, request)
    except EvaluationBudgetExceeded as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (InsufficientData, EventReviewRequired) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (EventOutsideScope, UnknownSegment) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (OSError, ValueError, KeyError, TypeError):
        logger.exception("Error al evaluar un escenario vial")
        raise HTTPException(status_code=503, detail="No fue posible evaluar el escenario")
    if output is None:
        raise HTTPException(status_code=404, detail="El incidente no existe")
    return output
