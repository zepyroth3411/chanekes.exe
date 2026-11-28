
"""Utilidades compartidas de geometría y persistencia vial de NEXUS.

La red única se encuentra en data/networks/chihuahua_master.
Incluye importación OSM local, caché, estados y consultas espaciales.
"""

from __future__ import annotations
import hashlib
from functools import lru_cache
from shapely.geometry import box, shape
from shapely.strtree import STRtree

import json
import logging
import math
import os
from threading import Lock

from pathlib import Path
from typing import Any


logger = logging.getLogger("nexus.roads")
_STATUS_LOCK = Lock()


# --------------------------------------------------
# CONFIGURACIÓN
# --------------------------------------------------

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

RUNTIME_DATA_DIR = Path(os.getenv("NEXUS_DATA_DIR", str(DATA_DIR)))
STATUS_FILE = RUNTIME_DATA_DIR / "road_status.json"

NETWORKS_DIR = DATA_DIR / "networks"
MASTER_ID = "chihuahua_master"
MASTER_DIR = NETWORKS_DIR / MASTER_ID
MASTER_GEOJSON = MASTER_DIR / "roads.geojson"
MASTER_GRAPH = MASTER_DIR / "road_graph.json"
SOURCE_FILE = DATA_DIR / "source" / "chihuahua.osm"
INITIAL_BBOX = (-106.0815, 28.6275, -106.0685, 28.6385)


MAX_SECTOR_SPAN = 0.025


# --------------------------------------------------
# FILTROS DE VÍAS VEHICULARES
# --------------------------------------------------

ALLOWED_HIGHWAYS = {
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
    "tertiary",
    "tertiary_link",
    "unclassified",
    "residential",
    "living_street",
    "service",
    "road",
}

BLOCKED_ACCESS = {
    "no",
    "private",
}

BLOCKED_SERVICE = {
    "parking_aisle",
    "driveway",
    "drive-through",
}


# --------------------------------------------------
# UTILIDADES
# --------------------------------------------------

def _plain_name(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(str(item) for item in value)

    return str(value or "Sin nombre")


def _osm_id(value: Any) -> str:
    if isinstance(value, list):
        return "-".join(
            sorted(str(item) for item in value)
        )

    return str(
        value if value is not None else "unknown"
    )


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None

    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        if path == STATUS_FILE:
            logger.warning("road_status.json está vacío; se interpretará como sin estados")
            return {}
        raise ValueError(f"Archivo JSON vacío: {path}")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido en {path}; no se modificó") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Se esperaba objeto JSON en {path}")
    return data


def _write_json(path: Path, data: Any) -> None:
    """Escribe un JSON mediante archivo temporal."""

    path.parent.mkdir(parents=True, exist_ok=True)

    temporary = path.with_name(path.name + ".tmp")

    temporary.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    temporary.replace(path)


# --------------------------------------------------
# ESTADOS VIALES
# --------------------------------------------------

def read_road_statuses() -> dict[str, dict[str, Any]]:
    """Consulta los estados persistidos."""

    data = _read_json(STATUS_FILE)
    return data if data is not None else {}


def save_road_statuses(
    statuses: dict[str, dict[str, Any]],
) -> None:
    """Guarda los estados sin modificar las geometrías."""

    _write_json(STATUS_FILE, statuses)


def update_road_status(
    segment_id: str,
    status: str,
    is_simulated: bool = True,
) -> None:
    """Guarda el estado de un segmento."""

    if status not in (
        "normal",
        "congested",
        "blocked",
    ):
        raise ValueError("Estado vial inválido")

    with _STATUS_LOCK:
        statuses = read_road_statuses()
        statuses[segment_id] = {
            "status": status,
            "is_simulated": is_simulated,
        }
        save_road_statuses(statuses)

    logger.info(
        "Segmento actualizado | id=%s | status=%s",
        segment_id,
        status,
    )


def apply_road_statuses(
    collection: dict[str, Any],
) -> dict[str, Any]:
    """Aplica los estados guardados a una colección GeoJSON."""

    statuses = read_road_statuses()

    # Copiar propiedades: no modificar la red maestra cacheada.
    features = []
    for original in collection.get("features", []):
        feature = {**original, "properties": dict(original["properties"])}
        properties = feature["properties"]
        saved = statuses.get(properties.get("segment_id"))
        if isinstance(saved, dict) and saved.get("status") in ("normal", "congested", "blocked"):
            properties["status"] = saved["status"]
            properties["is_simulated"] = saved.get("is_simulated", True)
        features.append(feature)

    return {**collection, "features": features}


# --------------------------------------------------
# CONVERSIÓN DE GRAFOS
# --------------------------------------------------

def build_network_data(
    graph: Any,
    network_id: str,
    bbox: tuple[float, float, float, float],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Genera GeoJSON y grafo JSON desde una red OSMnx."""

    nodes = {
        str(node_id): {
            "id": str(node_id),
            "lon": float(data["x"]),
            "lat": float(data["y"]),
        }
        for node_id, data in graph.nodes(data=True)
    }

    features_by_id: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []

    for u, v, key, data in graph.edges(
        keys=True,
        data=True,
    ):
        osmid = _osm_id(data.get("osmid"))

        a, b = sorted((int(u), int(v)))
        segment_id = f"osm_{a}_{b}_{osmid}"

        geometry = data.get("geometry")

        if geometry is not None:
            coords = [
                [float(x), float(y)]
                for x, y in geometry.coords
            ]
        else:
            coords = [
                [
                    nodes[str(u)]["lon"],
                    nodes[str(u)]["lat"],
                ],
                [
                    nodes[str(v)]["lon"],
                    nodes[str(v)]["lat"],
                ],
            ]

        length = round(
            float(data.get("length", 0)),
            1,
        )

        # Agrupar sentidos inversos visualmente
        if segment_id not in features_by_id:
            features_by_id[segment_id] = {
                "type": "Feature",
                "id": segment_id,
                "properties": {
                    "segment_id": segment_id,
                    "name": _plain_name(
                        data.get("name")
                    ),
                    "highway": _plain_name(
                        data.get("highway")
                    ),
                    "osmid": osmid,
                    "length_m": length,
                    "status": "normal",
                    "source": "OpenStreetMap / OSMnx",
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": coords,
                },
            }

        # Conservar dirección para simulaciones
        edges.append({
            "u": str(u),
            "v": str(v),
            "key": int(key),
            "segment_id": segment_id,
            "length_m": length,
        })

    if not features_by_id:
        raise RuntimeError(
            "No se encontraron segmentos en el sector"
        )

    collection = {
        "type": "FeatureCollection",
        "features": list(features_by_id.values()),
    }

    graph_export = {
        "network_id": network_id,
        "source": "OpenStreetMap / OSMnx",
        "bbox": list(bbox),
        "nodes": list(nodes.values()),
        "edges": edges,
    }

    return collection, graph_export


# --------------------------------------------------
# VALIDACIÓN DE SECTORES
# --------------------------------------------------

def validate_sector_bbox(
    bbox: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    """Valida y normaliza las coordenadas del sector."""

    west, south, east, north = bbox

    if not all(math.isfinite(x) for x in bbox):
        raise ValueError("Coordenadas inválidas")

    if not (
        -180 <= west < east <= 180
        and -90 <= south < north <= 90
    ):
        raise ValueError(
            "El área geográfica es inválida"
        )

    if (
        east - west > MAX_SECTOR_SPAN
        or north - south > MAX_SECTOR_SPAN
    ):
        raise ValueError(
            "El sector es demasiado grande. "
            "Acerca el mapa y vuelve a intentarlo."
        )

    normalized = (
        round(west, 6),
        round(south, 6),
        round(east, 6),
        round(north, 6),
    )

    if (
        normalized[0] >= normalized[2]
        or normalized[1] >= normalized[3]
    ):
        raise ValueError(
            "El sector es demasiado pequeño"
        )

    return normalized



def _values(value: object) -> set[str]:
    """Normaliza etiquetas OSM que pueden ser listas."""

    if isinstance(value, (list, tuple, set)):
        return {
            str(item).lower()
            for item in value
        }

    if value is None:
        return set()

    return {str(value).lower()}


def is_vehicle_road(data: dict) -> bool:
    """Determina si una arista representa una vía vehicular."""

    highways = _values(data.get("highway"))

    if not highways.intersection(ALLOWED_HIGHWAYS):
        return False

    for tag in ("access", "vehicle", "motor_vehicle", "motorcar"):
        if _values(data.get(tag)).intersection(BLOCKED_ACCESS):
            return False

    if _values(data.get("service")).intersection(BLOCKED_SERVICE):
        return False

    return True


def import_chihuahua_master() -> dict:
    """Importa el XML local como red vial maestra."""

    if not SOURCE_FILE.is_file():
        raise FileNotFoundError(
            f"No se encontró el archivo OSM: {SOURCE_FILE}"
        )

    if MASTER_GEOJSON.exists() and MASTER_GRAPH.exists():
        collection = json.loads(
            MASTER_GEOJSON.read_text(encoding="utf-8")
        )
        graph_data = json.loads(
            MASTER_GRAPH.read_text(encoding="utf-8")
        )

        if (
            collection.get("type") != "FeatureCollection"
            or not isinstance(collection.get("features"), list)
            or graph_data.get("network_id") != MASTER_ID
            or not isinstance(graph_data.get("edges"), list)
        ):
            raise ValueError(
                "La red maestra existente no tiene el formato esperado"
            )

        return {
            "status": "ok",
            "network_id": MASTER_ID,
            "segments": len(collection["features"]),
            "cached": True,
        }

    logger.info("Leyendo OSM local: %s", SOURCE_FILE)

    import networkx as nx
    import osmnx as ox

    # Sin simplificar: filtramos antes de consolidar
    # segmentos para no mezclar tipos de vías.
    graph = ox.graph.graph_from_xml(
        SOURCE_FILE,
        bidirectional=False,
        simplify=False,
        retain_all=True,
    )

    original_edges = graph.number_of_edges()

    logger.info(
        "Grafo leído: %d nodos, %d aristas",
        graph.number_of_nodes(),
        original_edges,
    )

    # Eliminar vías no vehiculares.
    invalid_edges = [
        (u, v, key)
        for u, v, key, data in graph.edges(
            keys=True,
            data=True,
        )
        if not is_vehicle_road(data)
    ]

    graph.remove_edges_from(invalid_edges)

    # Quitar nodos que ya no están conectados.
    graph.remove_nodes_from(list(nx.isolates(graph)))

    if graph.number_of_edges() == 0:
        raise RuntimeError(
            "El XML no contiene vías vehiculares utilizables"
        )

    logger.info(
        "Filtro vehicular: %d aristas conservadas",
        graph.number_of_edges(),
    )

    # Simplificar intersecciones y tramos.
    graph = ox.simplification.simplify_graph(graph)

    lons = [
        float(data["x"])
        for _, data in graph.nodes(data=True)
    ]

    lats = [
        float(data["y"])
        for _, data in graph.nodes(data=True)
    ]

    bbox = (
        min(lons),
        min(lats),
        max(lons),
        max(lats),
    )

    collection, graph_export = build_network_data(
        graph,
        MASTER_ID,
        bbox,
    )

    graph_export["offline"] = True
    graph_export["source_file"] = SOURCE_FILE.name

    _write_json(MASTER_GEOJSON, collection)
    _write_json(MASTER_GRAPH, graph_export)

    result = {
        "status": "ok",
        "network_id": MASTER_ID,
        "nodes": graph.number_of_nodes(),
        "edges": graph.number_of_edges(),
        "segments": len(collection["features"]),
        "filtered_edges": len(invalid_edges),
        "bbox": list(bbox),
        "cached": False,
    }

    logger.info(
        "Red maestra importada: %d segmentos",
        result["segments"],
    )

    return result

# --------------------------------------------------
# CONSULTA LOCAL DE LA RED MAESTRA
# --------------------------------------------------

@lru_cache(maxsize=1)
def load_master_network() -> tuple[dict, dict]:
    """Carga la red maestra una vez y reutiliza sus datos."""

    if not MASTER_GEOJSON.is_file():
        raise FileNotFoundError(
            "No existe el GeoJSON maestro de Chihuahua"
        )

    if not MASTER_GRAPH.is_file():
        raise FileNotFoundError(
            "No existe el grafo maestro de Chihuahua"
        )

    with MASTER_GEOJSON.open(encoding="utf-8") as file:
        collection = json.load(file)

    with MASTER_GRAPH.open(encoding="utf-8") as file:
        graph = json.load(file)

    if (
        collection.get("type") != "FeatureCollection"
        or not isinstance(collection.get("features"), list)
        or graph.get("network_id") != MASTER_ID
        or not isinstance(graph.get("nodes"), list)
        or not isinstance(graph.get("edges"), list)
    ):
        raise ValueError(
            "Los archivos maestros no tienen el formato esperado"
        )

    logger.info(
        "Red maestra cargada: %d segmentos, %d aristas",
        len(collection["features"]),
        len(graph["edges"]),
    )

    return collection, graph




@lru_cache(maxsize=1)
def get_master_feature_index() -> dict[str, dict]:
    """Índice por ID para validación rápida de estados viales."""
    collection, _ = load_master_network()
    return {
        feature["properties"]["segment_id"]: feature
        for feature in collection["features"]
    }


def get_master_feature_by_id(segment_id: str) -> dict | None:
    return get_master_feature_index().get(segment_id)

# --------------------------------------------------
# EXTRAER SECTORES LOCALES
# --------------------------------------------------

def extract_local_sector(
    bbox: tuple[float, float, float, float],
) -> dict:
    """Genera un sector desde la red maestra local."""

    bbox = validate_sector_bbox(bbox)

    bbox_key = json.dumps(bbox)

    sector_hash = hashlib.sha256(
        bbox_key.encode("utf-8")
    ).hexdigest()[:12]

    # Prefijo distinto al de las descargas con Overpass
    sector_id = f"local_sector_{sector_hash}"

    sector_dir = NETWORKS_DIR / sector_id

    geojson_file = sector_dir / "roads.geojson"
    graph_file = sector_dir / "road_graph.json"

    # Reutilizar sector ya generado
    if geojson_file.is_file() and graph_file.is_file():
        with geojson_file.open(encoding="utf-8") as file:
            saved_collection = json.load(file)

        with graph_file.open(encoding="utf-8") as file:
            saved_graph = json.load(file)

        if (
            saved_collection.get("type") != "FeatureCollection"
            or not isinstance(
                saved_collection.get("features"),
                list,
            )
            or saved_graph.get("network_id") != sector_id
            or saved_graph.get("source_network") != MASTER_ID
            or not isinstance(saved_graph.get("edges"), list)
        ):
            raise ValueError(
                "Los archivos locales del sector son inválidos"
            )

        return {
            "status": "ok",
            "network_id": sector_id,
            "source_network": MASTER_ID,
            "bbox": list(bbox),
            "segments": len(saved_collection["features"]),
            "edges": len(saved_graph["edges"]),
            "cached": True,
            "offline": True,
        }

    # Utilizar el mismo índice espacial que alimentará el mapa.
    master_graph = load_master_network()[1]
    selected_features = get_roads_in_bbox(bbox)["features"]
    selected_ids = {
        feature["properties"]["segment_id"]
        for feature in selected_features
    }

    if not selected_features:
        raise ValueError(
            "No se encontraron calles en el área seleccionada"
        )

    # Conservar todas las aristas dirigidas
    # asociadas a los segmentos seleccionados.
    selected_edges = [
        edge
        for edge in master_graph["edges"]
        if edge["segment_id"] in selected_ids
    ]

    # Obtener los nodos necesarios para esas aristas
    node_ids = set()

    for edge in selected_edges:
        node_ids.add(edge["u"])
        node_ids.add(edge["v"])

    selected_nodes = [
        node
        for node in master_graph["nodes"]
        if node["id"] in node_ids
    ]

    sector_collection = {
        "type": "FeatureCollection",
        "features": selected_features,
    }

    sector_graph = {
        "network_id": sector_id,
        "source_network": MASTER_ID,
        "source": "OpenStreetMap / NEXUS Offline",
        "offline": True,
        "bbox": list(bbox),
        "nodes": selected_nodes,
        "edges": selected_edges,
    }

    # Guardar sin alterar la red maestra
    _write_json(
        geojson_file,
        sector_collection,
    )

    _write_json(
        graph_file,
        sector_graph,
    )

    result = {
        "status": "ok",
        "network_id": sector_id,
        "source_network": MASTER_ID,
        "bbox": list(bbox),
        "segments": len(selected_features),
        "nodes": len(selected_nodes),
        "edges": len(selected_edges),
        "cached": False,
        "offline": True,
    }

    logger.info(
        "Sector local generado: %s | %d segmentos",
        sector_id,
        len(selected_features),
    )

    return result


# --------------------------------------------------
# ÍNDICE ESPACIAL DE LA RED MAESTRA
# --------------------------------------------------

@lru_cache(maxsize=1)
def get_master_spatial_index():
    """Construye una sola vez el índice de calles."""

    collection, _ = load_master_network()

    features = []
    geometries = []

    for feature in collection["features"]:
        geometry_data = feature.get("geometry")

        if not geometry_data:
            continue

        geometry = shape(geometry_data)

        if geometry.is_empty:
            continue

        features.append(feature)
        geometries.append(geometry)

    tree = STRtree(geometries)

    logger.info(
        "Índice espacial listo: %d segmentos",
        len(features),
    )

    return tree, features


# --------------------------------------------------
# CONSULTAR CALLES POR VIEWPORT
# --------------------------------------------------

def get_roads_in_bbox(
    bbox: tuple[float, float, float, float],
) -> dict:
    """Devuelve las calles que cruzan el área visible.

    No genera archivos ni consulta Overpass.
    """

    bbox = validate_viewport_bbox(bbox)

    tree, features = get_master_spatial_index()

    region = box(*bbox)

    # Shapely 2 devuelve índices de geometrías.
    indices = tree.query(
        region,
        predicate="intersects",
    )

    selected = [
        features[int(index)]
        for index in indices
    ]

    collection = {
        "type": "FeatureCollection",
        "features": selected,
    }

    # Copiar propiedades antes de aplicar estados: no mutar el cache.
    collection = apply_road_statuses(collection)

    logger.info(
        "Viewport consultado: %d segmentos",
        len(selected),
    )

    return collection





def validate_viewport_bbox(bbox: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """Valida la pantalla; límite independiente del sector de simulación."""
    west, south, east, north = bbox
    if not all(math.isfinite(x) for x in bbox):
        raise ValueError("Coordenadas inválidas")
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Área geográfica inválida")
    if east - west > 0.25 or north - south > 0.25:
        raise ValueError("Área demasiado grande, acerca el mapa")
    normalized = (round(west, 6), round(south, 6), round(east, 6), round(north, 6))
    if normalized[0] >= normalized[2] or normalized[1] >= normalized[3]:
        raise ValueError("Área demasiado pequeña")
    return normalized


def get_roads() -> dict[str, Any]:
    """Compatibilidad con mapa actual; ya consulta maestro y solo sector inicial."""
    return get_roads_in_bbox(INITIAL_BBOX)


def get_road_graph() -> dict[str, Any]:
    """Grafo maestro completo. No usar en el mapa, solo simulaciones."""
    return load_master_network()[1]


def get_network_info() -> dict[str, Any]:
    roads, graph = load_master_network()
    return {"status": "ok", "network_id": MASTER_ID, "offline": True,
            "segments": len(roads["features"]), "nodes": len(graph["nodes"]),
            "edges": len(graph["edges"]), "message": "Red maestra disponible"}
