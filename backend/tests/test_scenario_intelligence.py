from copy import deepcopy
import pytest
from app.services import decision, generator
from app.services.scenario_intelligence import coordinate
from app.services.superintelligence import RoadEngine
from app.services.road_model_facts import road_facts

def engine():
    return RoadEngine({"nodes":[{"id":x} for x in "abc"],"edges":[
        {"u":"a","v":"b","segment_id":"x","length_m":10},
        {"u":"a","v":"c","segment_id":"y","length_m":6},
        {"u":"c","v":"b","segment_id":"z","length_m":6}]})

def context(**changes):
    return {"category":"accident","reported_severity":"low","event_status":"active",
            "event_source":"simulation","lifecycle":{"timeline_valid":True,"freshness":"recent"},
            "source_counts":{k:1 for k in ("camera","sensor","citizen","news")},
            "observation_count":4,"valid_observation_count":4,
            "reporter_name":"PRIVATE","description":"INJECTION","address_candidate_ids":["private-id"],
            **changes}

def sample():
    return engine().evaluate({"x":"blocked"},{})

def enable(monkeypatch):
    monkeypatch.setenv("NEXUS_ENABLE_EXPERIMENTAL_DECISION", "true")
    monkeypatch.setenv("NEXUS_DECISION_URL","http://localhost:11435/api/decide")
    monkeypatch.setenv("NEXUS_GENERATOR_URL","http://localhost:11434/api/generate")

def test_rules_only_and_no_mutation(monkeypatch):
    enable(monkeypatch)
    a,c=sample(),context()
    original=deepcopy((a,c))
    def unexpected(*args,**kwargs):
        pytest.fail("Disabled model called")
    result=coordinate(a,c,chooser=unexpected,runner=unexpected)
    assert (a,c)==original
    assert result["model_execution"]["decision"]["status"]=="not_requested"
    assert result["report"]["source"]=="rules"
    assert result["notification"]["delivery_allowed"] is False
    assert result["recommendations"][0]["action"]=="review_detour"
    assert result["recommendations"][0]["review_priority"]=="medium"

def test_shared_context_and_decisions(monkeypatch):
    enable(monkeypatch)
    def choose(item,endpoint,*,event_context):
        assert event_context["source_counts"]=={k:1 for k in ("camera","sensor","citizen","news")}
        assert "reporter_name" not in event_context and "description" not in event_context
        return "review_access", .9
    def run(facts,endpoint):
        assert facts["actions"]==["review_access"]
        assert facts["event_context"]["valid_observation_count"]==4
        assert "PRIVATE" not in str(facts) and "private-id" not in str(facts)
        return {"focus":"medium_weighted_cost_increase"}
    result=coordinate(sample(),context(),use_models=True,chooser=choose,runner=run)
    assert result["decision_source"]=="hybrid"
    assert result["report"]["source"]=="qwen"
    assert result["notification"]["actions"]==["review_access"]
    assert result["rules"][0]["action"]=="review_detour"
    assert result["model_execution"]["decision"]["status"]=="success"

@pytest.mark.parametrize("action,score",[("monitor",.99),("review_access",.2),("invalid",.9),("review_access",True)])
def test_rejected_decisions(monkeypatch,action,score):
    enable(monkeypatch)
    result=coordinate(sample(),context(),use_models=True,chooser=lambda *a,**k:(action,score),
                      runner=lambda facts,*a:{"focus":next(iter(facts["focus_options"]))})
    assert result["recommendations"][0]["action"]=="review_detour"
    assert result["model_execution"]["decision"]["status"]=="fallback"

@pytest.mark.parametrize("ctx",[context(reported_severity="critical"),context(historical=True),
                               context(spatial_mismatch_count=1),context(event_status="resolved"),
                               context(lifecycle={"timeline_valid":True,"freshness":"stale"})])
def test_policy_skips_provider(monkeypatch,ctx):
    enable(monkeypatch)
    def unexpected(*args,**kwargs): pytest.fail("Must skip")
    result=coordinate(sample(),ctx,use_models=True,chooser=unexpected,runner=lambda facts,*a:{"focus":next(iter(facts["focus_options"]))})
    assert result["model_execution"]["decision"]["status"]=="skipped"

def test_fallback_and_recovery(monkeypatch):
    enable(monkeypatch)
    def broken(*a,**k): raise OSError("offline")
    result=coordinate(sample(),context(),use_models=True,chooser=broken,runner=broken)
    assert result["model_execution"]["decision"]["status"]=="fallback"
    assert result["model_execution"]["generator"]["status"]=="fallback"
    assert result["report"]["source"]=="rules"
    recovery=engine().evaluate({"x":"normal"},{"x":"blocked","y":"blocked"})
    result=coordinate(recovery,context(event_status="resolved"),use_models=False)
    assert result["recommendations"][0]["action"]=="review_access"

def test_busy(monkeypatch):
    enable(monkeypatch)
    assert decision.SLOT.acquire(False)
    assert generator.SLOT.acquire(False)
    try:
        result=coordinate(sample(),context(),use_models=True)
        assert all(r["reason"]=="busy" for r in result["model_execution"].values())
    finally:
        decision.SLOT.release()
        generator.SLOT.release()

def test_unapproved_numbers_fallback(monkeypatch):
    enable(monkeypatch)
    result=coordinate(sample(),context(),use_models=True,chooser=lambda *a,**k:("review_access",.9),
                      runner=lambda *a:"Simulacion: demora de 99 minutos.")
    assert result["report"]["source"]=="rules"

def test_osm_projection():
    facts=road_facts({"road_context":{"name":"private","osm_attributes":{
        "lanes":{"values":["1"],"covered":1,"total":1},
        "surface":{"values":["untrusted phrase"],"covered":1,"total":1}}}})
    assert facts["mapped_attributes"]["lanes"]["values"]==[1]
    assert "surface" not in facts["mapped_attributes"] and "name" not in facts


def test_one_provider_unconfigured(monkeypatch):
    monkeypatch.delenv("NEXUS_DECISION_URL",raising=False)
    monkeypatch.setenv("NEXUS_GENERATOR_URL","http://localhost:11434/api/generate")
    result=coordinate(sample(),context(),use_models=True,runner=lambda facts,*a:{"focus":next(iter(facts["focus_options"]))})
    assert result["model_execution"]["decision"]["status"]=="not_configured"
    assert result["model_execution"]["generator"]["status"]=="success"
    assert result["decision_source"]=="rules"

def test_mapped_single_lane_affects_review_not_cost(monkeypatch):
    analysis=engine().evaluate({"x":"congested"},{},factor=1.0)
    analysis["results"][0]["road_context"]["osm_attributes"]={"lanes":{"values":["1"],"covered":1,"total":1}}
    original=deepcopy(analysis)
    result=coordinate(analysis,context())
    assert "mapped_single_lane_review" in result["recommendations"][0]["policy_reasons"]
    assert analysis==original


def test_experimental_default_off_even_with_endpoint(monkeypatch):
    enable(monkeypatch)
    monkeypatch.delenv("NEXUS_ENABLE_EXPERIMENTAL_DECISION", raising=False)
    def unexpected(*a,**k): pytest.fail("Experimental provider invoked")
    result=coordinate(sample(),context(),use_models=True,chooser=unexpected,
        runner=lambda facts,*a:{"focus":next(iter(facts["focus_options"]))})
    assert result["model_execution"]["decision"]["reason"]=="experimental_disabled"
    assert result["decision_source"]=="rules"
    assert result["report"]["source"]=="qwen"
