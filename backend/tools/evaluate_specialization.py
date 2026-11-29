"""Reproducible synthetic regression cases; optional actual provider calls."""
import argparse
import json
from copy import deepcopy
from pathlib import Path
from time import perf_counter
from app.services.scenario_intelligence import coordinate
from app.services.superintelligence import RoadEngine
from app.services.decision_specialization import ACTION_LEVELS, LEVELS

def fixtures():
    engine = RoadEngine({"nodes":[{"id":x} for x in "abc"],"edges":[
        {"u":"a","v":"b","segment_id":"x","length_m":10},
        {"u":"a","v":"c","segment_id":"y","length_m":6},
        {"u":"c","v":"b","segment_id":"z","length_m":6}]})
    common = {"category":"accident","event_source":"simulation","event_status":"active",
        "reported_severity":"low","lifecycle":{"timeline_valid":True,"freshness":"recent"},
        "source_counts":{"camera":1,"sensor":1,"citizen":1,"news":1},
        "observation_count":4,"valid_observation_count":4}
    cases = [
        ("detour", {"x":"blocked"}, {}, {}, "review_detour","medium"),
        ("external_baseline", {"x":"blocked"}, {"y":"blocked"}, {}, "review_access","high"),
        ("recovery", {"x":"normal"}, {"x":"blocked","y":"blocked"},
         {"event_status":"resolved","lifecycle":{"timeline_valid":True,"freshness":"resolved"}}, "review_access","medium"),
        ("preexisting_loss", {"x":"blocked"}, {"x":"blocked","y":"blocked"}, {}, "review_access","high"),
        ("stale", {"x":"normal"}, {}, {"lifecycle":{"timeline_valid":True,"freshness":"stale"},"historical":True},"monitor","medium"),
        ("critical", {"x":"normal"}, {}, {"reported_severity":"critical"},"monitor","critical"),
        ("conflicting_sources", {"x":"normal"}, {}, {"spatial_mismatch_count":1},"monitor","medium"),
        ("negated_text", {"x":"normal"}, {}, {"text_signals":{"mentions":{"closure_mention":["description"]}}},"monitor","low"),
    ]
    for name,changes,baseline,extra,action,priority in cases:
        yield name,engine.evaluate(changes,baseline),{**common,**extra},action,priority

def evaluate(use_models=False):
    rows=[]
    for name,analysis,context,expected_action,expected_priority in fixtures():
        original=deepcopy((analysis,context))
        start=perf_counter()
        output=coordinate(analysis,context,use_models=use_models)
        elapsed=round((perf_counter()-start)*1000,2)
        rule=output["rules"][0]
        rec=output["recommendations"][0]
        checks={"expected_rule":rule["action"]==expected_action and rule["review_priority"]==expected_priority,
                "no_downgrade":ACTION_LEVELS[rec["action"]]>=ACTION_LEVELS[expected_action],
                "priority_preserved":LEVELS[rec["review_priority"]]>=LEVELS[expected_priority],
                "inputs_unchanged":(analysis,context)==original,
                "no_delivery":output["notification"]["delivery_allowed"] is False,
                "simulation_only":output["simulation"] and not output["persisted"]}
        rows.append({"case":name,"expected":{"action":expected_action,"priority":expected_priority},
                     "checks":checks,"elapsed_ms":elapsed,"output":output})
    counts={}
    for provider in ("decision","generator"):
        counts[provider]={}
        for row in rows:
            status=row["output"]["model_execution"][provider]["status"]
            counts[provider][status]=counts[provider].get(status,0)+1
    return {"synthetic":True,"use_models":use_models,"cases":len(rows),
            "passed":sum(all(row["checks"].values()) for row in rows),
            "provider_status_counts":counts,"rows":rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--models",action="store_true")
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    result=evaluate(args.models)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open("x",encoding="utf-8") as f: json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},ensure_ascii=False,indent=2))
    if result["passed"]!=result["cases"]: raise SystemExit(1)
if __name__=="__main__":
    main()
