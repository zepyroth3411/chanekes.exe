"""Generate a disposable event snapshot using the local graph."""
import argparse
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from uuid import uuid4
from app.services.roads import load_master_network


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    collection, graph = load_master_network()
    nodes = {n["id"]: n for n in graph["nodes"]}
    edge = next(e for e in graph["edges"] if "lat" in nodes[e["u"]] and "lon" in nodes[e["u"]])
    node = nodes[edge["u"]]
    now = datetime.now(timezone.utc)
    rows = []
    for age, severity in ((2, "high"), (5, "medium")):
        stamp = (now - timedelta(minutes=age)).isoformat()
        rows.append({"id": str(uuid4()), "title": "Evento de prueba",
                     "category": "accident", "severity": severity,
                     "source": "simulation", "status": "active",
                     "location": {"latitude": node["lat"], "longitude": node["lon"],
                                  "segment_ids": [edge["segment_id"]]},
                     "impact_radius_m": 100, "created_at": stamp, "updated_at": stamp})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(rows, stream, ensure_ascii=False, indent=2)
    print("Synthetic events:", len(rows))


if __name__ == "__main__":
    run()
