"""Preview event drafts from a local event snapshot. No writes or delivery."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from functools import lru_cache
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform
from shapely.strtree import STRtree
from app.services.roads import load_master_network
from app.services.superintelligence import get_engine
from app.services.notification_context import context, recent_events
from app.services.notification_generator import draft

PROJECT = Transformer.from_crs("EPSG:4326", "EPSG:32613", always_xy=True)

@lru_cache(maxsize=1)
def spatial_index():
    collection, _ = load_master_network()
    shapes, ids = [], []
    for feature in collection["features"]:
        geometry = shape(feature["geometry"])
        if geometry.is_empty:
            continue
        shapes.append(transform(PROJECT.transform, geometry))
        ids.append(feature["properties"]["segment_id"])
    return STRtree(shapes), ids


def spatial(lat, lon, radius):
    if not -90 <= lat <= 90 or not -180 <= lon <= 180 or not 0 <= radius <= 1000:
        raise ValueError("Invalid event location")
    if radius == 0:
        return []
    tree, ids = spatial_index()
    region = transform(PROJECT.transform, Point(lon, lat)).buffer(radius)
    return sorted({ids[int(i)] for i in tree.query(region, predicate="intersects")})


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--minutes", type=int, default=15)
    parser.add_argument("--event-id")
    parser.add_argument("--kind", choices=("incident_alert", "receipt", "resolved", "recent_digest"), default="incident_alert")
    args = parser.parse_args()
    events = json.loads(args.snapshot.read_text(encoding="utf-8"))
    if not isinstance(events, list):
        parser.error("Expected event list")
    recent = recent_events(events, datetime.now(timezone.utc), args.minutes)
    selected = [e for e in events if str(e["id"]) == args.event_id] if args.event_id else recent[:10]
    if args.event_id and len(selected) != 1:
        parser.error("Event not found or duplicate ID")
    engine = get_engine()
    for event in selected:
        facts = context(event, engine, spatial, recent)
        print(json.dumps({"context": facts, "draft": draft(facts, args.kind)}, ensure_ascii=False))


if __name__ == "__main__":
    run()
