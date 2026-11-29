"""Integrated incident evaluation: explicit hypothetical changes over a read-only road graph."""
from __future__ import annotations

from typing import Literal, Annotated
from functools import lru_cache
import hashlib
import os
import json
from time import monotonic
from app.services.superintelligence import EvaluationBudgetExceeded
from app.services.roads import MASTER_GRAPH, MASTER_GEOJSON, get_master_feature_by_id
from uuid import UUID
from datetime import datetime, timezone
from app.services.observations import list_for_event
from app.services.evaluation_context import build_context
from app.services.event_lifecycle import normalized

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.events import get_event
from app.services.impact_adapter import collect_event_candidates
from app.services.superintelligence import get_engine
from app.services.scenario_intelligence import coordinate

Effect = Literal["unchanged", "reduced_capacity", "closed", "restore_access"]
RoadStatus = Literal["normal", "congested", "blocked"]
EFFECT_TO_STATUS = {"reduced_capacity": "congested", "closed": "blocked", "restore_access": "normal"}


class HypotheticalChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    segment_id: str = Field(min_length=1, max_length=256)
    effect: Effect


class EventEvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contract_version: Literal["1.0"] = "1.0"
    scenario_id: str = Field(min_length=1, max_length=80)
    changes: list[HypotheticalChange] = Field(min_length=1, max_length=10)
    baseline: dict[Annotated[str, Field(min_length=1, max_length=256)], RoadStatus] = Field(default_factory=dict, max_length=100)
    historical: bool = False
    use_models: bool = False
    congestion_factor: float = Field(default=2, ge=1, le=10, allow_inf_nan=False)

    @model_validator(mode="after")
    def unique_changes(self):
        if len({c.segment_id for c in self.changes}) != len(self.changes):
            raise ValueError("Los segmentos de un escenario deben ser únicos")
        return self


class InsufficientData(ValueError):
    pass


class EventReviewRequired(ValueError):
    pass


@lru_cache(maxsize=1)
def graph_revision():
    digest = hashlib.sha256()
    for path in (MASTER_GRAPH, MASTER_GEOJSON):
        with path.open('rb') as stream:
            digest.update(hashlib.file_digest(stream, 'sha256').digest())
    return digest.hexdigest()


class EventOutsideScope(ValueError):
    pass


def scenario_geometry(analysis, selected_states):
    """Bounded, read-only geometry for a local scenario preview."""
    groups = {"selected": set(selected_states), "before": set(), "after": set()}
    for row in analysis["results"]:
        for kind in ("before", "after"):
            if row[kind]:
                groups[kind].update(row[kind]["segment_ids"])
    features = []
    omitted = 0
    for kind, ids in groups.items():
        for segment_id in sorted(ids):
            if len(features) >= 120:
                omitted += 1
                continue
            feature = get_master_feature_by_id(segment_id)
            geometry = feature.get("geometry") if feature else None
            if not geometry or geometry.get("type") not in ("LineString", "MultiLineString"):
                omitted += 1
                continue
            item = {"type": "Feature", "geometry": geometry, "properties": {
                "kind": kind, "status": selected_states.get(segment_id, "normal"),
                "segment_id": segment_id}}
            if len(json.dumps(features + [item], separators=(",", ":"))) > 24000:
                omitted += 1
                continue
            features.append(item)
    return {"type": "FeatureCollection", "features": features, "omitted": omitted}


def evaluate_event(event_id: UUID, request: EventEvaluationRequest) -> dict | None:
    event = get_event(event_id)
    if event is None:
        return None

    valid_ids, _, _, _ = collect_event_candidates(event)
    allowed = set(valid_ids)
    if not allowed:
        raise InsufficientData('No valid event candidates')
    selected_ids = {c.segment_id for c in request.changes}
    if not selected_ids.issubset(allowed):
        raise EventOutsideScope("Un segmento seleccionado no pertenece al impacto del evento")
    for change in request.changes:
        if change.effect == "reduced_capacity" and request.baseline.get(change.segment_id) == "blocked":
            raise EventOutsideScope("Use explicit restoration before reducing capacity on a blocked segment")

    # "unchanged" means retain baseline, not forcibly mark the road normal.
    selected_states = {
        c.segment_id: (
            request.baseline.get(c.segment_id, "normal") if c.effect == "unchanged"
            else EFFECT_TO_STATUS[c.effect]
        )
        for c in request.changes
    }
    observations = list_for_event(event_id) or []
    context = build_context(event.model_dump(mode='json'), [o.model_dump(mode='json') for o in observations[-200:]], datetime.now(timezone.utc))
    context['observations_omitted'] = max(0, len(observations)-200)
    context['historical'] = request.historical
    life = context['lifecycle']
    if not life['timeline_valid'] or (not request.historical and life['freshness'] == 'stale'):
        raise EventReviewRequired('Event timeline requires review; historical evaluation is available')
    if not request.historical and event.status == 'resolved' and any(c.effect in ('closed', 'reduced_capacity') for c in request.changes):
        raise EventReviewRequired('Resolved event requires historical mode for new restrictions')
    engine = get_engine()
    analysis = engine.evaluate(selected_states, request.baseline, request.congestion_factor, deadline=monotonic()+5.0)
    address = normalized(event.location.address)
    context['address_candidate_ids'] = sorted({x['segment_id'] for x in analysis['results']
        if address and (name := normalized(x['road_context'].get('name'))) and name != 'sin nombre'
        and ' '+name+' ' in ' '+address+' '})
    flags = []
    if context['observations_after_resolution']:
        flags.append('observations_after_resolution')
    if context['spatial_mismatch_count']:
        flags.append('observation_spatial_mismatch')
    if context['observations_omitted']:
        flags.append('observation_context_truncated')
    if life['freshness'] == 'stale':
        flags.append('stale_event_historical_only')
    if context['text_signals']['mentions'] or context['observation_text_mentions']:
        flags.append('unverified_text_requires_review')
    context['review_flags'] = flags
    coordinated = coordinate(analysis, context, use_models=request.use_models and os.getenv('NEXUS_ENABLE_MODELS', '').lower() == 'true')
    output = {
        "contract_version": "1.0",
        "event_id": str(event_id),
        "scenario_id": request.scenario_id,
        "simulation": True,
        "persisted": False,
        "metric_type": "weighted_distance_cost",
        "assumptions": [
            "Los efectos fueron elegidos explícitamente; el radio no significa cierre real.",
            "El baseline contiene solo estados declarados; los demás segmentos se consideran normales.",
            "Capacidad reducida se aproxima como un multiplicador del costo por distancia.",
        ],
        "selection": [c.model_dump() for c in request.changes],
        "analysis": analysis,
        "map_geometry": scenario_geometry(analysis, selected_states),
        "rules": coordinated["rules"],
        "recommendations": coordinated["recommendations"],
        "decision_source": coordinated["decision_source"],
        "policy_version": coordinated["policy_version"],
        "report": coordinated["report"],
        "notification": coordinated["notification"],
        "status": "completed",
        "event_context": context,
        "event_revision": event.updated_at.isoformat(),
        "graph_revision": graph_revision(),
        "requires_review": True,
        "model_execution": coordinated["model_execution"],
        "metrics": {"evaluated_directions": len(analysis["results"]), "lost_connections": sum(x["lost_connection"] for x in analysis["results"]), "recovered_connections": sum(x["recovered_connection"] for x in analysis["results"])},
        "model_inference_verified": coordinated["model_inference_verified"],
        "limitations": [
            "No se mide flujo vehicular, velocidad, demora en minutos ni rutas en tiempo real.",
            "Se comparan rutas dirigidas únicamente para extremos de los segmentos seleccionados.",
        ],
    }

    if len(json.dumps(output, ensure_ascii=False, separators=(',', ':')).encode('utf-8')) > 1048576:
        raise EvaluationBudgetExceeded('Evaluation response exceeds 1 MiB')
    return output
