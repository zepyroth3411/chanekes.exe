"""API de registro, resolución y análisis espacial de eventos NEXUS."""
from __future__ import annotations

import logging
from uuid import UUID
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.schemas.events import EventCreate, EventStatus, EventSource, UrbanEvent
from app.services.events import create_event, create_public_event, get_event, list_events, resolve_event
from app.services.spatial_impact import get_affected_segment_ids

logger = logging.getLogger("nexus.events")
router = APIRouter(prefix="/events", tags=["Urban Events"])


class EventImpactResponse(BaseModel):
    event_id: UUID
    impact_radius_m: float
    manual_segment_ids: list[str] = Field(default_factory=list)
    affected_segment_ids: list[str] = Field(default_factory=list)
    affected_count: int


@router.post("", response_model=UrbanEvent, status_code=201)
async def register_event(data: EventCreate):
    try:
        return await run_in_threadpool(create_event, data)
    except (OSError, ValueError):
        logger.exception("Error al registrar evento")
        raise HTTPException(500, detail="No fue posible registrar el evento")



class PublicEventCreate(EventCreate):
    visitor_id: UUID


@router.post("/public", response_model=UrbanEvent, status_code=201)
async def register_public_event(data: PublicEventCreate):
    """Limited anonymous reports for the collaborative demonstration."""
    if not data.reporter_name or not data.reporter_name.strip():
        raise HTTPException(422, detail="Escribe tu nombre o apodo antes de publicar")
    if data.source != EventSource.SIMULATION:
        raise HTTPException(422, detail="Solo se admiten incidentes simulados")
    try:
        event_data = EventCreate.model_validate(data.model_dump(exclude={"visitor_id"}))
        return await run_in_threadpool(create_public_event, event_data, data.visitor_id)
    except ValueError as exc:
        if str(exc) == "rate_limit":
            raise HTTPException(429, detail="Alcanzaste el límite de 3 reportes cada 15 minutos") from exc
        if str(exc) == "global_limit":
            raise HTTPException(429, detail="La demo alcanzó el límite temporal de reportes; inténtalo más tarde") from exc
        logger.exception("Error al validar incidente público")
        raise HTTPException(500, detail="No fue posible registrar el evento") from exc
    except OSError as exc:
        logger.exception("Error al guardar incidente público")
        raise HTTPException(500, detail="No fue posible guardar el evento") from exc

@router.get("", response_model=list[UrbanEvent])
async def read_events(status: EventStatus | None = Query(default=None)):
    try:
        return await run_in_threadpool(list_events, status)
    except (OSError, ValueError):
        logger.exception("Error al consultar eventos")
        raise HTTPException(500, detail="No fue posible consultar los eventos")


@router.get("/{event_id}", response_model=UrbanEvent)
async def read_event(event_id: UUID):
    try:
        event = await run_in_threadpool(get_event, event_id)
    except (OSError, ValueError):
        logger.exception("Error al consultar evento")
        raise HTTPException(500, detail="No fue posible consultar el evento")
    if event is None:
        raise HTTPException(404, detail="El evento no existe")
    return event


@router.patch("/{event_id}/resolve", response_model=UrbanEvent)
async def mark_event_resolved(event_id: UUID):
    try:
        event = await run_in_threadpool(resolve_event, event_id)
    except (OSError, ValueError):
        logger.exception("Error al resolver evento")
        raise HTTPException(500, detail="No fue posible resolver el evento")
    if event is None:
        raise HTTPException(404, detail="El evento no existe")
    return event


@router.post("/{event_id}/impact", response_model=EventImpactResponse)
async def calculate_event_impact(event_id: UUID):
    """Calcula segmentos geométricos afectados. No muta registros ni calles."""
    try:
        event = await run_in_threadpool(get_event, event_id)
    except (OSError, ValueError):
        logger.exception("Error consultando evento para impacto | id=%s", event_id)
        raise HTTPException(500, detail="No fue posible consultar el evento")
    if event is None:
        raise HTTPException(404, detail="El evento no existe")

    manual = list(dict.fromkeys(event.location.segment_ids))
    try:
        spatial = await run_in_threadpool(
            get_affected_segment_ids,
            event.location.latitude,
            event.location.longitude,
            event.impact_radius_m,
        )
    except (FileNotFoundError, ValueError, OSError):
        logger.exception("Error calculando impacto | id=%s", event_id)
        raise HTTPException(503, detail="No fue posible calcular el impacto espacial")

    affected = sorted(set(manual) | set(spatial))
    return EventImpactResponse(
        event_id=event.id,
        impact_radius_m=event.impact_radius_m,
        manual_segment_ids=manual,
        affected_segment_ids=affected,
        affected_count=len(affected),
    )
