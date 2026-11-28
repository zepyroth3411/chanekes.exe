"""Read-only bounded directed-road projection for client vehicle simulation."""
from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException, Query
from starlette.concurrency import run_in_threadpool

from app.services.vehicle_network import directed_vehicle_network

router = APIRouter(prefix="/roads", tags=["Vehicle Simulation"])
logger = logging.getLogger("nexus.vehicle_network")


@router.get("/vehicle-network")
async def vehicle_network(
    west: float = Query(..., allow_inf_nan=False),
    south: float = Query(..., allow_inf_nan=False),
    east: float = Query(..., allow_inf_nan=False),
    north: float = Query(..., allow_inf_nan=False),
):
    try:
        return await run_in_threadpool(directed_vehicle_network, (west, south, east, north))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (OSError, KeyError, TypeError):
        logger.exception("No se pudo consultar la red vehicular")
        raise HTTPException(status_code=503, detail="Red vial no disponible")
