"""Check optional metadata against the full master network without changing routing."""
import argparse
import json
from collections import Counter
from pathlib import Path
from app.services.osm_metadata import load_metadata
from app.services.road_model_facts import osm_facts
from app.services.roads import MASTER_GRAPH, MASTER_GEOJSON, load_master_network
from app.services.superintelligence import RoadEngine
from app.services.scenario_intelligence import coordinate

def run(path):
    metadata = load_metadata(path, MASTER_GRAPH, MASTER_GEOJSON)
    collection, graph = load_master_network()
    engine = RoadEngine(graph, collection["features"])
    tags = metadata["segments"]
    if set(tags) != set(engine.context.properties):
        raise ValueError("Metadata coverage does not match master features")
    typed = Counter()
    complete = Counter()
    single_lane = []
    for sid, raw in tags.items():
        facts = osm_facts(raw)
        typed.update(facts.keys())
        complete.update(k for k,v in facts.items() if v["coverage_complete"])
        lanes = facts.get("lanes", {})
        if sid in engine.segments and lanes.get("coverage_complete") and not lanes.get("mixed_or_unparsed") and lanes.get("values") == [1]:
            single_lane.append(sid)
    sample = sorted(single_lane)[:3]
    if not sample:
        raise ValueError("No mapped single-lane segments found for enrichment check")
    baseline = {sid:engine.evaluate({sid:"congested"}, {}, factor=1.0) for sid in sample}
    # Only this isolated test engine receives the metadata; no source files are edited.
    engine.context.metadata = metadata
    context = {"category":"roadwork","reported_severity":"low","event_status":"active",
               "event_source":"simulation","lifecycle":{"timeline_valid":True,"freshness":"recent"}}
    checks = []
    for sid in sample:
        enriched = engine.evaluate({sid:"congested"}, {}, factor=1.0)
        def without_context(result):
            return {**result,"results":[{k:v for k,v in row.items() if k!="road_context"} for row in result["results"]]}
        bundle = coordinate(enriched, context)
        checks.append({"segment_id":sid,
                       "routing_unchanged":without_context(baseline[sid])==without_context(enriched),
                       "single_lane_review":all("mapped_single_lane_review" in rec["policy_reasons"] for rec in bundle["recommendations"]),
                       "no_delivery":bundle["notification"]["delivery_allowed"] is False})
    return {"segments":len(tags),"typed_attribute_coverage":dict(typed),
            "complete_source_coverage":dict(complete),"mapped_single_lane_segments":len(single_lane),
            "restriction_relations_context_only":len(metadata["restrictions"]),
            "sample_cases":len(checks),"passed":sum(all(v for k,v in row.items() if k!="segment_id") for row in checks),
            "checks":checks}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("metadata",type=Path)
    args=p.parse_args()
    result=run(args.metadata)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result["passed"]!=result["sample_cases"]: raise SystemExit(1)
if __name__=="__main__": main()
