"""Read-only full-network benchmark; results are environment-specific."""
import argparse
import json
import math
import platform
import random
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Thread
from app.services.superintelligence import get_engine, EvaluationBudgetExceeded
from app.services.spatial_impact import get_spatial_index
import psutil

def percentile(values, q):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered)*q)-1)] if ordered else None

def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--workers", type=int, nargs="+", default=[1,2,4,8])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 100 or not all(1 <= n <= 8 for n in args.workers):
        parser.error("Invalid benchmark bounds")
    process = psutil.Process()
    stop = Event()
    peak = [process.memory_info().rss]
    def sample():
        while not stop.wait(.02):
            peak[0] = max(peak[0], process.memory_info().rss)
    sampler = Thread(target=sample, daemon=True)
    sampler.start()
    try:
        rss_before = process.memory_info().rss
        start, cpu = time.perf_counter(), time.process_time()
        engine = get_engine()
        load = {"seconds": time.perf_counter()-start, "cpu_seconds":time.process_time()-cpu,
                "rss_before_bytes":rss_before,"rss_after_bytes":process.memory_info().rss}
        start = time.perf_counter()
        get_spatial_index()
        spatial = {"seconds":time.perf_counter()-start,"rss_after_bytes":process.memory_info().rss}
        ids = sorted(engine.segments)
        rng = random.Random(args.seed)
        cases = []
        for size in (1,5,10):
            scenarios = [{sid:"blocked" for sid in rng.sample(ids,size)} for _ in range(args.repeats)]
            # Include one deterministic structural stress case.
            vulnerable = [sid for sid in ids if any(engine.context.describe(sid,u,v)["weak_bridge"]
                          for u,v,_,_ in engine.segments[sid])]
            if vulnerable:
                first = vulnerable[0]
                scenarios[0] = {sid:"blocked" for sid in [first]+rng.sample([x for x in ids if x!=first],size-1)}
            for workers in args.workers:
                def evaluate(changes):
                    started = time.perf_counter()
                    try:
                        result = engine.evaluate(changes, {}, deadline=time.monotonic()+5)
                        return ((time.perf_counter()-started)*1000,
                                len(json.dumps(result).encode()),False)
                    except EvaluationBudgetExceeded:
                        return ((time.perf_counter()-started)*1000,0,True)
                start,cpu = time.perf_counter(),time.process_time()
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    rows = list(pool.map(evaluate,scenarios))
                wall=time.perf_counter()-start
                durations=[r[0] for r in rows if not r[2]]
                cases.append({"segments":size,"workers":workers,"requests":len(rows),
                              "timeouts":sum(r[2] for r in rows),
                              "mean_ms":statistics.mean(durations) if durations else None,
                              "p50_ms":percentile(durations,.5),"p95_ms":percentile(durations,.95),
                              "p99_ms":percentile(durations,.99),"cpu_seconds":time.process_time()-cpu,
                              "wall_seconds":wall,"requests_per_second":len(rows)/wall,
                              "max_analysis_bytes":max(r[1] for r in rows)})
        print(json.dumps({"platform":platform.platform(),"cpu_count":psutil.cpu_count(),
                          "nodes":len(engine.nodes),"segments":len(ids),"load":load,"spatial":spatial,
                          "sampled_peak_rss_bytes":max(peak[0],process.memory_info().rss),
                          "cases":cases},indent=2))
    finally:
        stop.set()
        sampler.join()

if __name__ == "__main__":
    run()
