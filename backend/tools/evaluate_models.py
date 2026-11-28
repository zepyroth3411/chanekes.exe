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


def stress_cases(engine):
    """Small controlled network-independent scenario suite."""
    ids = sorted(engine.segments)
    if not ids:
        raise ValueError("Empty network")
    first = ids[0]
    second = ids[-1]
    yield ({first: "congested"}, {}, "congestion")
    yield ({first: "blocked"}, {}, "closure")
    if first != second:
        yield ({first: "blocked", second: "blocked"}, {}, "multiple_closures")
    yield ({first: "normal"}, {first: {"status": "blocked"}}, "reopening")
    yield ({first: "blocked"}, {first: {"status": "blocked"}}, "already_blocked")


def evaluate(engine, count, seed, use_models, suite="random"):
    scenarios = ((c, {}, None) for c in cases(engine, count, seed)) if suite == "random" else stress_cases(engine)
    for index, (changes, stored, label) in enumerate(scenarios):
        start = perf_counter()
        analysis = engine.simulate(changes, 2.0, stored)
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
            "baseline": "synthetic_stored" if stored else "all_normal", "seed": seed,
            **({"suite": label, "stored": stored} if label else {}),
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
    parser.add_argument("--suite", choices=("random", "stress"), default="random")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.count <= 300:
        parser.error("count must be between 1 and 300")
    engine = get_engine()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        for row in evaluate(engine, args.count, args.seed, args.models, args.suite):
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            print("case", row["case"], row["seconds"], row["decisions"]["mode"],
                  row["report"]["source"] if row["report"] else "not_requested")


if __name__ == "__main__":
    run()
