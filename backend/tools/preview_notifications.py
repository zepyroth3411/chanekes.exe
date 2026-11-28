"""Preview notification drafts from a snapshot or the local Core."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from app.schemas.events import UrbanEvent
from app.services.event_notifications import previews, from_core
from app.services.spatial_impact import get_affected_segment_ids
from app.services.superintelligence import get_engine


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, nargs="?")
    parser.add_argument("--core", action="store_true")
    parser.add_argument("--minutes", type=int, default=15)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--event-id")
    parser.add_argument("--kind", choices=("incident_alert", "receipt", "resolved", "recent_digest"), default="incident_alert")
    args = parser.parse_args()
    if args.core == bool(args.snapshot):
        parser.error("Select either a snapshot or --core")
    options = dict(minutes=args.minutes, limit=args.limit, event_id=args.event_id, kind=args.kind)
    if args.core:
        result = from_core(**options)
    else:
        raw = json.loads(args.snapshot.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            parser.error("Expected event list")
        events = [UrbanEvent.model_validate(e).model_dump(mode="json") for e in raw]
        result = previews(events, engine=get_engine(), spatial=get_affected_segment_ids,
                          now=datetime.now(timezone.utc), **options)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run()
