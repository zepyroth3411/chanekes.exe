"""Typed public shape of the private evaluation contract."""
from typing import Literal, Any
from pydantic import BaseModel
from app.services.event_evaluation import HypotheticalChange

class RouteResult(BaseModel):
    node_ids: list[str]
    segment_ids: list[str]
    distance_m: float
    weighted_cost: float

class DirectionResult(BaseModel):
    segment_id: str
    origin_node: str
    target_node: str
    new_status: Literal["normal", "congested", "blocked"]
    previous_status: Literal["normal", "congested", "blocked"]
    before: RouteResult | None
    after: RouteResult | None
    recovered_connection: bool
    road_context: dict[str, Any]
    cost_change_pct: float | None
    lost_connection: bool
    impact: Literal["high", "medium", "low", "unknown"]

class Analysis(BaseModel):
    is_simulated: Literal[True]
    method: Literal["directed_dijkstra"]
    congestion_factor: float
    results: list[DirectionResult]
    scope: Literal["affected_segment_endpoints"]
    baseline: Literal["explicit_states"]
    baseline_states: dict[str, Literal["normal", "congested", "blocked"]]
    metric_type: Literal["weighted_distance_cost"]
    persisted: Literal[False]

class Recommendation(BaseModel):
    segment_id: str
    origin_node: str
    target_node: str
    action: Literal["review_access", "review_detour", "monitor"]
    note: str
    decision_source: Literal["rules", "laya"]
    requires_review: Literal[True]
    review_priority: Literal["low", "medium", "high", "critical"]
    policy_reasons: list[str]
    model_score: float | None = None

class Metrics(BaseModel):
    evaluated_directions: int
    lost_connections: int
    recovered_connections: int

class ProviderExecution(BaseModel):
    status: Literal["not_requested", "not_configured", "skipped", "fallback", "success"]
    inference_verified: bool = False
    model: str | None = None
    reason: str | None = None
    elapsed_ms: int | None = None

class ModelExecution(BaseModel):
    decision: ProviderExecution
    generator: ProviderExecution

class AdvisoryReport(BaseModel):
    summary: str
    computed_summary: str
    source: Literal["rules", "qwen"]
    model: str | None = None
    requires_review: Literal[True]
    rendering: Literal["grounded_templates_v1"]
    focus: str
    focus_source: Literal["rules", "qwen"]
    execution: ProviderExecution

class NotificationDraft(BaseModel):
    title: str
    body: str
    source: Literal["rules"]
    review_priority: Literal["low", "medium", "high", "critical"]
    actions: list[Literal["review_access", "review_detour", "monitor"]]
    requires_review: Literal[True]
    delivery_allowed: Literal[False]
    kind: Literal["scenario_review"]

class EventEvaluationResponse(BaseModel):
    contract_version: Literal["1.0"]
    event_id: str
    scenario_id: str
    simulation: Literal[True]
    persisted: Literal[False]
    metric_type: Literal["weighted_distance_cost"]
    assumptions: list[str]
    selection: list[HypotheticalChange]
    analysis: Analysis
    map_geometry: dict[str, Any] | None = None
    rules: list[Recommendation]
    recommendations: list[Recommendation]
    decision_source: Literal["rules", "hybrid"]
    policy_version: str
    report: AdvisoryReport
    notification: NotificationDraft
    status: Literal["completed"]
    event_context: dict[str, Any]
    event_revision: str
    graph_revision: str
    requires_review: Literal[True]
    model_execution: ModelExecution
    metrics: Metrics
    model_inference_verified: bool
    limitations: list[str]
