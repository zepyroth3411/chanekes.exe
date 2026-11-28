"""Contrato read-only para preparar escenarios antes del motor de decisiones."""
from __future__ import annotations

from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field


class SegmentCandidate(BaseModel):
    segment_id: str
    association: Literal["manual", "spatial", "both"]


class ScenarioTemplate(BaseModel):
    effect: Literal["unchanged", "reduced_capacity", "closed", "restore_access"]
    model_status: Literal["retain_baseline", "normal", "congested", "blocked"]
    title: str
    assumption: str


class EventImpactPreparation(BaseModel):
    contract_version: Literal["1.0"] = "1.0"
    event_id: UUID
    data_mode: Literal["simulation"] = "simulation"
    status: Literal["ready_for_selection", "no_segments", "selection_required"]
    spatial_radius_m: float = Field(ge=0)
    candidates_total: int = Field(ge=0)
    candidates_offset: int = Field(ge=0)
    candidates_limit: int = Field(ge=1)
    candidates: list[SegmentCandidate]
    has_more: bool
    invalid_manual_segment_ids: list[str]
    invalid_spatial_segment_ids: list[str] = Field(default_factory=list)
    event_source: Literal['manual', 'simulation', 'external']
    max_model_segments: int = 10
    selected_changes: list[dict[str, str]] = Field(default_factory=list)
    scenario_templates: list[ScenarioTemplate]
    assumptions: list[str]
    limitations: list[str]
