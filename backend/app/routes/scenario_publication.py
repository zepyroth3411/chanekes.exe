from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from app.services.operator_access import require_operator
from app.services.scenario_publication import list_published, publish, withdraw

router = APIRouter(prefix="/published-scenarios", tags=["Published simulations"])

@router.get("")
def read_published():
    return list_published()

@router.post("/{event_id}/{scenario_id}/publish", dependencies=[Depends(require_operator)])
def publish_preview(event_id: UUID, scenario_id: UUID):
    try:
        return publish(event_id, scenario_id)
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc)) from exc

@router.post("/{event_id}/withdraw", dependencies=[Depends(require_operator)])
def withdraw_preview(event_id: UUID):
    return {"removed": withdraw(event_id)}
