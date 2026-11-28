"""Compare rule and model outputs on reproducible road scenarios."""
import argparse
import json
import random
from pathlib import Path
from time import perf_counter
from app.services.superintelligence import get_engine, suggest
from app.services.decision import enrich
from app.services.generator import report


def cases(engine, count, seed):
    rng = random.Random(seed)
    ids = sorted(engine.segments)
    if not ids:
        raise ValueError("Empty network")
    for index in range(count):
        size = min(len(ids), 2 if index % 4 == 3 else 1)
        changes = {sid: ("blocked" if (index + j) % 2 == 0 else "congested")
                   for j, sid in enumerate(rng.sample(ids, size))}
        yield changes


def evaluate(engine, count, seed, use_models):
    for index, changes in enumerate(cases(engine, count, seed)):
        start = perf_counter()
        analysis = engine.simulate(changes, 2.0, {})
        baseline = suggest(analysis)
        graph_seconds = perf_counter() - start
        start = perf_counter()
        decisions = enrich(analysis, baseline) if use_models else baseline
        decision_seconds = perf_counter() - start
        start = perf_counter()
        output = report(analysis, decisions) if use_models else None
        report_seconds = perf_counter() - start
        yield {
            "case": index, "changes": changes, "synthetic": True,
            "baseline": "all_normal", "seed": seed,
            "analysis": analysis, "rules": baseline, "decisions": decisions,
            "report": output,
            "seconds": {"graph": graph_seconds, "decision": decision_seconds,
                        "report": report_seconds},
            "model_decisions": sum(r.get("decision_source") == "laya"
                                   for r in decisions["recommendations"]),
            "requires_human_review": True,
        }


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=12)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--models", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.count <= 300:
        parser.error("count must be between 1 and 300")
    engine = get_engine()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        for row in evaluate(engine, args.count, args.seed, args.models):
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            print("case", row["case"], row["seconds"], row["decisions"]["mode"],
                  row["report"]["source"] if row["report"] else "not_requested")


if __name__ == "__main__":
    run()
