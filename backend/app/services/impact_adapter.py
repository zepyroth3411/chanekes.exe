"""Adapta incidentes a candidatos viales, nunca a cierres automáticos."""
from __future__ import annotations

from uuid import UUID
from functools import lru_cache
from threading import Lock

from app.schemas.impact_adapter import EventImpactPreparation, ScenarioTemplate, SegmentCandidate
from app.services.events import get_event
from app.services.roads import load_master_network
from app.services.spatial_impact import get_affected_segment_ids


TEMPLATES = [
    ScenarioTemplate(effect="restore_access", model_status="normal", title="Restauracion hipotetica", assumption="Solo con seleccion expresa; no confirma reapertura fisica."),
    ScenarioTemplate(effect="unchanged", model_status="retain_baseline",
                     title="Sin restricción hipotética",
                     assumption="No se aplica ningún cambio vial sobre el segmento seleccionado."),
    ScenarioTemplate(effect="reduced_capacity", model_status="congested",
                     title="Capacidad reducida hipotética",
                     assumption="Solo en el motor experimental, el costo de distancia recibe un factor; no se conoce la capacidad ni la velocidad real."),
    ScenarioTemplate(effect="closed", model_status="blocked",
                     title="Cierre total hipotético",
                     assumption="Se elimina temporalmente el paso por el segmento elegido dentro del cálculo, no del mapa ni de la red guardada."),
]


_SEGMENT_LOCK = Lock()


def graph_segment_ids():
    with _SEGMENT_LOCK:
        return _cached_segment_ids()


@lru_cache(maxsize=1)
def _cached_segment_ids():
    _, graph = load_master_network()
    return frozenset(str(edge["segment_id"]) for edge in graph["edges"])


def collect_event_candidates(event):
    """Return the complete validated candidate set without pagination."""
    # The graph is cached by the existing Core and provides authoritative model IDs.
    graph_segments = graph_segment_ids()
    manual_ids = set(event.location.segment_ids)
    spatial_ids = set(get_affected_segment_ids(
        event.location.latitude, event.location.longitude, event.impact_radius_m
    )) if event.impact_radius_m > 0 else set()
    invalid_manual = sorted(manual_ids - graph_segments)
    valid_ids = sorted((manual_ids | spatial_ids) & graph_segments)

    return valid_ids, manual_ids, spatial_ids, invalid_manual


def prepare_event_impact(event_id: UUID, limit: int = 100, offset: int = 0) -> EventImpactPreparation | None:
    event = get_event(event_id)
    if event is None:
        return None

    valid_ids, manual_ids, spatial_ids, invalid_manual = collect_event_candidates(event)

    candidates = [
        SegmentCandidate(
            segment_id=segment_id,
            association=("both" if segment_id in manual_ids and segment_id in spatial_ids
                         else "manual" if segment_id in manual_ids else "spatial"),
        )
        for segment_id in valid_ids[offset:offset + limit]
    ]
    status = (
        "no_segments" if not valid_ids else
        "selection_required" if len(valid_ids) > 10 else "ready_for_selection"
    )
    return EventImpactPreparation(
        event_id=event.id,
        status=status,
        spatial_radius_m=event.impact_radius_m,
        candidates_total=len(valid_ids),
        candidates_offset=offset,
        candidates_limit=limit,
        candidates=candidates,
        has_more=(offset + limit < len(valid_ids)),
        invalid_manual_segment_ids=invalid_manual,
        invalid_spatial_segment_ids=sorted(spatial_ids - graph_segment_ids()),
        event_source=event.source,
        scenario_templates=TEMPLATES,
        assumptions=[
            "Cada candidato es un segmento que intersecta el radio o fue asociado manualmente.",
            "La selección de segmentos y el efecto hipotético corresponden al operador; no se generan cambios automáticamente.",
        ],
        limitations=[
            "Una intersección espacial no prueba cierre, congestión ni dirección del incidente.",
            "El motor experimental admite máximo 10 segmentos diferentes por evaluación.",
            "El factor de congestión es un multiplicador de distancia ponderada, no tiempo de viaje.",
        ],
    )
