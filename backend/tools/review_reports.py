"""Build review sheets from evaluation runs; never infer human quality scores."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean

RUBRIC = {"fidelity": 35, "relevance": 25, "coherence": 20,
          "limitations": 10, "clarity": 10}


def read_rows(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def review_rows(rows):
    for row in rows:
        results = row["analysis"]["results"]
        report = row.get("report") or {}
        yield {
            "case": row["case"],
            "source": report.get("source", "not_requested"),
            "directions": len(results),
            "lost_connections": sum(r["lost_connection"] for r in results),
            "no_route_after": sum(r["after"] is None for r in results),
            "impact_counts": json.dumps({k: sum(r["impact"] == k for r in results)
                                        for k in ("high", "medium", "low", "unknown")}),
            "actions": json.dumps(sorted({r["action"] for r in row["decisions"]["recommendations"]})),
            "summary": report.get("summary", ""),
            **dict.fromkeys(RUBRIC, ""),
            "critical_error": "",
            "notes": "",
        }


def score(row):
    if row.get("source") not in ("qwen", "rules"):
        return None
    if any(not row.get(k, "").strip() for k in RUBRIC):
        return None
    if row.get("critical_error", "").strip().lower() not in ("yes", "no"):
        return None
    values = {k: int(row[k]) for k in RUBRIC}
    if any(not 0 <= value <= 4 for value in values.values()):
        raise ValueError("Scores must be integers from 0 to 4")
    if row["critical_error"].strip().lower() == "yes":
        return 0.0
    return sum(values[k] / 4 * weight for k, weight in RUBRIC.items())


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("prepare")
    create.add_argument("input", type=Path)
    create.add_argument("output", type=Path)
    summary = sub.add_parser("score")
    summary.add_argument("input", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        rows = list(review_rows(read_rows(args.input)))
        if not rows:
            parser.error("No evaluation cases")
        with args.output.open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print("Review cases:", len(rows))
    else:
        with args.input.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        groups = {}
        for row in rows:
            result = score(row)
            if result is not None:
                groups.setdefault(row["source"], []).append(result)
        print(json.dumps({"total": len(rows), "reviewed": sum(map(len, groups.values())),
                          "groups": {k: {"count": len(v), "mean": round(mean(v), 2)}
                                     for k, v in groups.items()}}, indent=2))


if __name__ == "__main__":
    run()
