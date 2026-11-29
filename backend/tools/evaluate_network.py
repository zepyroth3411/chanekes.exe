"""Read-only smoke and bounded concurrency on the master network, with synthetic incidents."""
import argparse
import json
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter, monotonic
from app.services.superintelligence import get_engine
from app.services.spatial_impact import get_affected_segment_ids
from app.services.scenario_intelligence import coordinate
from app.services.decision_specialization import ACTION_LEVELS, LEVELS

def run(*, use_models=False, workers=1, count=6):
    if not 1 <= workers <= 2 or not 1 <= count <= 12:
        raise ValueError("Invalid smoke limits")
    started=perf_counter()
    engine=get_engine()
    load_ms=round((perf_counter()-started)*1000,2)
    ids=sorted(engine.segments)
    # Select real mapped segments; never imply the simulated incidents actually occurred.
    preferred=[sid for sid in ids if engine.context.properties.get(sid,{}).get("highway") in ("primary","secondary","tertiary")]
    chosen=random.Random(42).sample(preferred if len(preferred)>=count else ids,count)
    cases=[]
    for i,sid in enumerate(chosen):
        u,v,_,_=engine.segments[sid][0]
        lon,lat=engine.context.coordinates(u)
        candidates=set(get_affected_segment_ids(lat,lon,100)) & set(ids)
        changes={sid:("blocked" if i%2==0 else "congested")}
        if i%3==2:
            other=sorted(candidates-{sid})
            if other: changes[other[0]]="blocked"
        cases.append((i,changes,len(candidates),sid in candidates))
    def evaluate(case):
        i,changes,exposed,matched=case
        start=perf_counter()
        analysis=engine.evaluate(changes,{}, deadline=monotonic()+5.0)
        graph_ms=round((perf_counter()-start)*1000,2)
        context={"category":"accident","reported_severity":"high" if i%2==0 else "medium",
            "event_source":"simulation","event_status":"active","lifecycle":{"timeline_valid":True,"freshness":"recent"},
            "source_counts":{"camera":1,"sensor":1,"citizen":1,"news":1},"observation_count":4,"valid_observation_count":4}
        result=coordinate(analysis,context,use_models=use_models)
        checks={"spatial_match":matched,"not_persisted":not analysis["persisted"] and not result["persisted"],
                "no_delivery":result["notification"]["delivery_allowed"] is False,
                "directions_match":len(analysis["results"])==len(result["recommendations"]),
                "no_downgrade":all(ACTION_LEVELS[b["action"]]>=ACTION_LEVELS[a["action"]] and LEVELS[b["review_priority"]]>=LEVELS[a["review_priority"]] for a,b in zip(result["rules"],result["recommendations"],strict=True))}
        return {"case":i,"changes":changes,"spatial_candidates":exposed,"graph_ms":graph_ms,
                "elapsed_ms":round((perf_counter()-start)*1000,2),"checks":checks,"output":result}
    # Preload all shared resources above; one/two threads only, not an HTTP or production benchmark.
    with ThreadPoolExecutor(max_workers=workers) as pool: rows=list(pool.map(evaluate,cases))
    return {"synthetic":True,"network_nodes":len(engine.nodes),"network_segments":len(ids),"engine_load_ms":load_ms,
            "workers":workers,"use_models":use_models,"cases":len(rows),"passed":sum(all(r["checks"].values()) for r in rows),
            "generator_status_counts":dict(Counter(r["output"]["model_execution"]["generator"]["status"] for r in rows)),
            "graph_ms_max":max(r["graph_ms"] for r in rows),"elapsed_ms_max":max(r["elapsed_ms"] for r in rows),"rows":rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--models",action="store_true")
    p.add_argument("--workers",type=int,choices=(1,2),default=1)
    p.add_argument("--count",type=int,choices=range(1,13),default=6)
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    result=run(use_models=args.models,workers=args.workers,count=args.count)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open("x",encoding="utf-8") as f: json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},ensure_ascii=False,indent=2))
    if result["passed"]!=result["cases"]: raise SystemExit(1)
if __name__=="__main__": main()
