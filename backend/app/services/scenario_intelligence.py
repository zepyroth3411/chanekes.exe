"""Shared model coordination; Core owns event storage, authorization and HTTP."""
from copy import deepcopy
from math import isfinite
from time import monotonic
import os

from app.services import decision, generator, grounded_report
from app.services.decision_specialization import specialized_rules, eligible, LEVELS, ACTION_LEVELS
from app.services.model_event_context import project
from app.services.notification_generator import scenario_draft

def coordinate(analysis, event_context, *, use_models=False, chooser=None, runner=None):
    """Accept trusted Core analysis + event_context; no routing/state changes or delivery."""
    if analysis.get("is_simulated") is not True or analysis.get("persisted") is not False:
        raise ValueError("Expected read-only simulated analysis")
    context = project(event_context)
    rules = specialized_rules(analysis, context)
    decisions = deepcopy(rules)
    recs = decisions["recommendations"]
    state = {"status":"not_requested", "inference_verified":False}
    endpoint = os.getenv("NEXUS_DECISION_URL")
    if use_models:
        state = {"status":"not_configured", "inference_verified":False}
        if endpoint and not decision.experimental_enabled():
            state = {"status":"skipped","reason":"experimental_disabled","inference_verified":False}
        elif endpoint:
            candidates = [i for i,(item,rec) in enumerate(zip(analysis["results"], recs, strict=True))
                          if eligible(item,rec,context)]
            if not candidates:
                state = {"status":"skipped","reason":"policy_no_eligible_direction","inference_verified":False}
            elif not decision.SLOT.acquire(blocking=False):
                state = {"status":"fallback","reason":"busy","inference_verified":False}
            else:
                started = monotonic()
                try:
                    i = max(candidates, key=lambda j: (LEVELS[recs[j]["review_priority"]],
                        ACTION_LEVELS[recs[j]["action"]], analysis["results"][j].get("cost_change_pct") or 0))
                    item = deepcopy(analysis["results"][i])
                    # Exclude untrusted street labels from provider input.
                    item.get("road_context", {}).pop("name", None)
                    action, score = (chooser or decision.choose)(item, endpoint, event_context=context)
                    if action not in ACTION_LEVELS or type(score) not in (int,float) or not isfinite(score) or not 0 <= score <= 1:
                        raise ValueError("Invalid decision")
                    state = {"status":"fallback","reason":"policy_rejected","inference_verified":True}
                    if score >= .6 and ACTION_LEVELS[action] >= ACTION_LEVELS[recs[i]["action"]]:
                        recs[i].update(action=action, note=decision.NOTES[action],
                            decision_source="laya", model_score=score)
                        decisions.update(mode="hybrid", model=decision.MODEL)
                        state = {"status":"success","inference_verified":True}
                except Exception:
                    state = {"status":"fallback","reason":"provider_error_or_invalid_response","inference_verified":False}
                finally:
                    decision.SLOT.release()
                    state["elapsed_ms"] = round((monotonic()-started)*1000)
    started = monotonic()
    report = grounded_report.report(analysis, decisions, context, runner=runner, use_model=use_models)
    generator_state = dict(report["execution"])
    if generator_state["status"] in ("success","fallback"):
        generator_state["elapsed_ms"] = round((monotonic()-started)*1000)
    notification = scenario_draft(analysis, decisions, context)
    return {"contract_version":"1.0","policy_version":rules["policy_version"],
            "simulation":True,"persisted":False,"requires_review":True,
            "rules":rules["recommendations"],"recommendations":recs,
            "decision_source": decisions["mode"],
            "model_inference_verified": state["inference_verified"] or generator_state["inference_verified"],
            "event_context":context,"report":report,"notification":notification,
            "model_execution":{"decision":{**state,"model":decision.MODEL},
                               "generator":{**generator_state,"model":generator.MODEL}}}
