"""HTTP contract for the NEXUS road engine."""
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator
from app.services.superintelligence import get_engine, run_scenario, suggest, UnknownSegment

from app.services.decision import configured, enrich
from app.services.generator import configured as generator_configured, report

from app.services.model_status import model_status, probe_models

router = APIRouter(prefix='/superintelligence', tags=['SuperInteligence'])


class RoadChange(BaseModel):
    segment_id: str = Field(min_length=1, max_length=256)
    status: Literal['normal', 'congested', 'blocked']


class AnalysisRequest(RoadChange):
    congestion_factor: float = Field(default=2.0, ge=1, le=10, allow_inf_nan=False)


class ScenarioRequest(BaseModel):
    changes: list[RoadChange] = Field(min_length=1, max_length=10)
    congestion_factor: float = Field(default=2.0, ge=1, le=10, allow_inf_nan=False)

    @model_validator(mode='after')
    def unique_segments(self):
        if len({c.segment_id for c in self.changes}) != len(self.changes):
            raise ValueError('Duplicate segment IDs')
        return self


def execute(changes, factor):
    try:
        return run_scenario(changes, factor)
    except UnknownSegment as exc:
        raise HTTPException(404, detail=f'Unknown segment: {exc}') from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(503, detail='Road network or status unavailable') from exc


@router.get('/health')
def health():
    try:
        engine = get_engine()
    except (OSError, ValueError) as exc:
        raise HTTPException(503, detail='Road network unavailable') from exc
    return {'status': 'ok', 'nodes': len(engine.nodes), 'segments': len(engine.segments),
            'decision_model': 'configured_unverified' if configured() else 'not_configured', 'generator_model': 'configured_unverified' if generator_configured() else 'not_configured',
            'recommendation_mode': 'rules'}


@router.post('/analyze')
def analyze(request: AnalysisRequest):
    return execute({request.segment_id: request.status}, request.congestion_factor)


@router.post('/simulate')
def simulate(request: ScenarioRequest):
    return execute({c.segment_id: c.status for c in request.changes}, request.congestion_factor)


@router.post('/recommend')
def recommend(request: ScenarioRequest):
    result = execute({c.segment_id: c.status for c in request.changes}, request.congestion_factor)
    decisions = enrich(result, suggest(result))
    return {'analysis': result, **decisions, 'report': report(result, decisions)}


@router.get('/models')
def models():
    return model_status()


@router.post('/models/probe')
def probe():
    return probe_models()
