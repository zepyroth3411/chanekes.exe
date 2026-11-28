"""Motor de intersección espacial: red vial maestra + influencia en metros."""
from __future__ import annotations

import json
import logging
import math
from functools import lru_cache
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform
from shapely.strtree import STRtree

logger = logging.getLogger("nexus.spatial_impact")
BASE_DIR = Path(__file__).resolve().parents[2]
ROADS_FILE = BASE_DIR / "data" / "networks" / "chihuahua_master" / "roads.geojson"
MAX_IMPACT_RADIUS_M = 1000
_TO_METERS = Transformer.from_crs("EPSG:4326", "EPSG:32613", always_xy=True)


class SpatialRoadIndex:
    """Carga y proyecta la red una sola vez por proceso."""

    def __init__(self) -> None:
        if not ROADS_FILE.is_file():
            raise FileNotFoundError(f"No se encontró la red vial: {ROADS_FILE}")
        with ROADS_FILE.open("r", encoding="utf-8") as stream:
            data = json.load(stream)
        if data.get("type") != "FeatureCollection":
            raise ValueError("roads.geojson debe ser una FeatureCollection")

        self.geometries = []
        self.segment_ids = []
        for feature in data.get("features", []):
            properties = feature.get("properties") or {}
            segment_id = properties.get("segment_id")
            geometry_data = feature.get("geometry")
            if not segment_id or not geometry_data:
                continue
            try:
                geometry = shape(geometry_data)
                if geometry.is_empty or geometry.geom_type not in ("LineString", "MultiLineString"):
                    continue
                projected = transform(_TO_METERS.transform, geometry)
                if projected.is_empty:
                    continue
                self.geometries.append(projected)
                self.segment_ids.append(str(segment_id))
            except (TypeError, ValueError) as error:
                logger.warning("Segmento omitido | id=%s | error=%s", segment_id, error)

        if not self.geometries:
            raise ValueError("No se encontraron segmentos válidos")
        self.tree = STRtree(self.geometries)
        logger.info("Índice espacial listo | segmentos=%s", len(self.geometries))


@lru_cache(maxsize=1)
def get_spatial_index() -> SpatialRoadIndex:
    return SpatialRoadIndex()


def get_affected_segment_ids(latitude: float, longitude: float, radius_m: float) -> list[str]:
    """Consulta espacial de segmentos intersectados, sin modificar la red."""
    if not math.isfinite(latitude) or not -90 <= latitude <= 90:
        raise ValueError("Latitud fuera de rango")
    if not math.isfinite(longitude) or not -180 <= longitude <= 180:
        raise ValueError("Longitud fuera de rango")
    if not math.isfinite(radius_m) or not 0 <= radius_m <= MAX_IMPACT_RADIUS_M:
        raise ValueError("Radio fuera del rango permitido")
    if radius_m == 0:
        return []

    index = get_spatial_index()
    projected_point = transform(_TO_METERS.transform, Point(longitude, latitude))
    circle = projected_point.buffer(radius_m)
    matches = index.tree.query(circle, predicate="intersects")
    result = sorted({index.segment_ids[int(i)] for i in matches})
    logger.info(
        "Impacto espacial | lat=%.6f | lon=%.6f | radius=%.1fm | segmentos=%d",
        latitude, longitude, radius_m, len(result),
    )
    return result
