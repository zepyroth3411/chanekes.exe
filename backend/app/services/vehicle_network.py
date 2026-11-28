"""Bounded directed graph projection for browser-only synthetic vehicles.

Returns compact, explicitly directed edges. Never returns the full road graph and
never reads or changes persisted road statuses.
"""
from __future__ import annotations

from functools import lru_cache
from math import cos, radians
from typing import Any

from app.services.roads import load_master_network, validate_sector_bbox

MAX_EDGES = 1800
MAX_QUERY_SPAN = 0.025


def _distance_squared(a: list[float], b: list[float]) -> float:
    scale = cos(radians((a[1] + b[1]) / 2))
    return ((a[0] - b[0]) * scale) ** 2 + (a[1] - b[1]) ** 2


@lru_cache(maxsize=1)
def _indexed_graph():
    collection, graph = load_master_network()
    nodes = {
        str(n["id"]): [float(n["lon"]), float(n["lat"])]
        for n in graph["nodes"]
    }
    geometry = {}
    for feature in collection["features"]:
        props = feature.get("properties") or {}
        sid = props.get("segment_id")
        shape = feature.get("geometry") or {}
        if not sid:
            continue
        if shape.get("type") == "LineString":
            paths = [shape.get("coordinates", [])]
        elif shape.get("type") == "MultiLineString":
            paths = shape.get("coordinates", [])
        else:
            continue
        geometry[str(sid)] = paths
    return nodes, graph["edges"], geometry


def directed_vehicle_network(bbox: tuple[float, float, float, float]) -> dict[str, Any]:
    west, south, east, north = validate_sector_bbox(bbox)
    nodes, edges, geom_by_id = _indexed_graph()
    selected = []
    for edge in edges:
        u, v = str(edge["u"]), str(edge["v"])
        a, b = nodes.get(u), nodes.get(v)
        if a is None or b is None:
            continue
        # Both endpoints inside the bounded viewport: intentionally incomplete
        # paths at the edge of the requested sector.
        if not (west <= a[0] <= east and south <= a[1] <= north
                and west <= b[0] <= east and south <= b[1] <= north):
            continue
        length = float(edge["length_m"])
        if not 0 < length < 100_000:
            continue
        sid = str(edge["segment_id"])
        paths = geom_by_id.get(sid, [])
        coords = None
        # GeoJSON geometry may represent the opposite direction. Orient a path
        # by its physical endpoints, only when it matches the directed edge.
        best = float("inf")
        for candidate in paths:
            if len(candidate) < 2:
                continue
            forward = _distance_squared(candidate[0], a) + _distance_squared(candidate[-1], b)
            reverse = _distance_squared(candidate[-1], a) + _distance_squared(candidate[0], b)
            if min(forward, reverse) < best:
                best = min(forward, reverse)
                coords = candidate if forward <= reverse else list(reversed(candidate))
        # Fallback is a straight visualization between real graph nodes,
        # flagged so consumers do not mistake it for surveyed geometry.
        precise = coords is not None and best < 0.0000002
        if not precise:
            coords = [a, b]
        selected.append({
            "segment_id": sid, "u": u, "v": v, "length_m": length,
            "coordinates": coords, "geometry_approximate": not precise,
        })
        if len(selected) > MAX_EDGES:
            raise ValueError("Zona demasiado densa para la simulación; acerca el zoom")
    return {
        "network_id": "chihuahua_master",
        "scope": "directed_viewport_only",
        "is_simulated": True,
        "edges": selected,
        "edge_count": len(selected),
        "max_edges": MAX_EDGES,
        "limitations": "La zona recorta conectividad; no incluye giros prohibidos ni velocidades reales.",
    }
