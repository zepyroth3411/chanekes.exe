"""API vial NEXUS: una sola fuente local (chihuahua_master)."""
from __future__ import annotations
import logging
import os
from typing import Literal
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from app.services.roads import (
    MASTER_ID, extract_local_sector, get_master_feature_by_id,
    get_network_info, get_road_graph, get_roads, get_roads_in_bbox,
    update_road_status,
)
router = APIRouter(prefix="/roads", tags=["Road Network"])
logger = logging.getLogger("nexus.roads")

class RoadStatusUpdate(BaseModel):
    status: Literal["normal", "congested", "blocked"]
    is_simulated: bool = True

class RoadSectorRequest(BaseModel):
    west: float = Field(allow_inf_nan=False)
    south: float = Field(allow_inf_nan=False)
    east: float = Field(allow_inf_nan=False)
    north: float = Field(allow_inf_nan=False)

def detail(exc: Exception, fallback: str) -> str:
    return f"{type(exc).__name__}: {str(exc)[:300]}" if os.getenv("APP_ENV", "development") == "development" else fallback

@router.get("")
def list_roads():
    """Zona inicial desde la red maestra; compatibilidad con frontend actual."""
    try:
        return get_roads()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(503, detail=detail(exc, "Red maestra no disponible")) from exc

@router.get("/viewport")
def road_viewport(
    west: float = Query(..., allow_inf_nan=False),
    south: float = Query(..., allow_inf_nan=False),
    east: float = Query(..., allow_inf_nan=False),
    north: float = Query(..., allow_inf_nan=False),
):
    try:
        return get_roads_in_bbox((west, south, east, north))
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(503, detail=detail(exc, "Red maestra no disponible")) from exc

@router.get("/graph")
def road_graph():
    try:
        return get_road_graph()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(503, detail=detail(exc, "Grafo maestro no disponible")) from exc

@router.post("/load")
def load_roads():
    """No realiza descargas externas; devuelve metadatos del maestro."""
    try:
        return get_network_info()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(503, detail=detail(exc, "Red maestra no disponible")) from exc

@router.patch("/{segment_id}/status")
def update_segment_status(segment_id: str, change: RoadStatusUpdate):
    try:
        feature = get_master_feature_by_id(segment_id)
        if feature is None:
            raise HTTPException(404, detail="Segmento inexistente en chihuahua_master")
        update_road_status(segment_id, change.status, change.is_simulated)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(503, detail=detail(exc, "Datos viales no disponibles")) from exc
    except OSError as exc:
        logger.exception("Error guardando estado de %s", segment_id)
        raise HTTPException(500, detail="No se pudo guardar el estado") from exc
    return {"segment_id": segment_id, "name": feature["properties"].get("name", "Sin nombre"),
            "status": change.status, "is_simulated": change.is_simulated,
            "message": "Estado actualizado correctamente"}

@router.post("/sectors")
async def import_road_sector(request: RoadSectorRequest):
    """Opcional para simulación: crea archivos locales de subgrafo."""
    bbox = (request.west, request.south, request.east, request.north)
    try:
        result = await run_in_threadpool(extract_local_sector, bbox)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(503, detail=detail(exc, "Red maestra no disponible")) from exc
    except OSError as exc:
        raise HTTPException(500, detail=detail(exc, "Error guardando sector")) from exc
    return {"status": "ok", "message": "Sector local disponible", **result}
