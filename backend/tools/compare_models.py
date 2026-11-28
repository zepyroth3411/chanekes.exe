"""Compare paired evaluation runs without treating model usage as accuracy."""
import argparse
import json
from math import ceil
from pathlib import Path
from statistics import mean, median
from tools.review_reports import read_rows, score
import csv


def indexed(rows):
    result = {row["case"]: row for row in rows}
    if not result or len(result) != len(rows):
        raise ValueError("Empty run or duplicate cases")
    return result


def timings(rows):
    output = {}
    for key in ("graph", "decision", "report"):
        values = sorted(row["seconds"][key] * 1000 for row in rows)
        output[key] = {"mean_ms": mean(values), "median_ms": median(values),
                       "p95_ms": values[ceil(.95 * len(values)) - 1]}
    return output


def compare(reference, candidate):
    left, right = indexed(reference), indexed(candidate)
    if left.keys() != right.keys():
        raise ValueError("Case sets differ")
    changed, inconsistent = 0, 0
    for key, a in left.items():
        b = right[key]
        if any(a.get(k) != b.get(k) for k in ("changes", "seed", "baseline", "suite", "stored")):
            raise ValueError("Scenario mismatch")
        inconsistent += a["analysis"] != b["analysis"]
        def actions(row):
            return {(r["segment_id"], r["origin_node"], r["target_node"]): r["action"]
                    for r in row["decisions"]["recommendations"]}
        changed += actions(a) != actions(b)
    sources = [ (r.get("report") or {}).get("source", "not_requested") for r in candidate]
    n = len(candidate)
    return {"cases": n, "graph_mismatches": inconsistent, "changed_decision_cases": changed,
            "decision_model_cases_pct": 100 * sum(r["model_decisions"] > 0 for r in candidate) / n,
            "report_sources": {s: sources.count(s) for s in sorted(set(sources))},
            "report_model_cases_pct": 100 * sources.count("qwen") / n,
            "rule_report_cases_pct": 100 * sources.count("rules") / n,
            "reference_latency": timings(reference), "candidate_latency": timings(candidate)}


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    result = compare(read_rows(args.reference), read_rows(args.candidate))
    if args.review:
        with args.review.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        groups = {}
        for row in rows:
            value = score(row)
            if value is not None:
                groups.setdefault(row["source"], []).append(value)
        result["human_review"] = {k: {"count": len(v), "mean": mean(v)} for k,v in groups.items()}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    run()
