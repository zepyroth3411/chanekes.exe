"""Inspect source XML and write optional metadata without modifying the network."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import Counter
from app.services.roads import SOURCE_FILE, MASTER_GEOJSON, MASTER_GRAPH
from app.services.osm_metadata import scan, way_ids, segment_tags


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    collection = json.loads(MASTER_GEOJSON.read_text(encoding="utf-8"))
    graph = json.loads(MASTER_GRAPH.read_text(encoding="utf-8"))
    refs = {f["properties"]["segment_id"]: way_ids(f["properties"].get("osmid"))
            for f in collection["features"]}
    raw = scan(SOURCE_FILE, {i for ids in refs.values() for i in ids},
               {str(n["id"]) for n in graph["nodes"]})
    segments = {sid: segment_tags(ids, raw["ways"]) for sid, ids in refs.items()}
    coverage = Counter(k for tags in segments.values() for k in tags)
    full = Counter(k for tags in segments.values() for k, item in tags.items()
                   if item["covered"] == item["total"])
    payload = {"version": "1", "graph_sha256": digest(MASTER_GRAPH),
               "geojson_sha256": digest(MASTER_GEOJSON), "source_sha256": digest(SOURCE_FILE),
               "segments": segments, "nodes": raw["nodes"], "restrictions": raw["restrictions"],
               "inventory": raw["inventory"],
               "coverage": {"segments": len(segments), "any_source_way": dict(coverage),
                            "all_source_ways": dict(full)}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False)
    print(json.dumps({"coverage": payload["coverage"], "inventory": raw["inventory"],
                      "restriction_relations": len(raw["restrictions"])}, indent=2))


if __name__ == "__main__":
    run()
