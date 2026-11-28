"""Optional source metadata; no changes to routing or the master export."""
from collections import Counter
from xml.etree.ElementTree import iterparse
from functools import lru_cache
from math import isfinite

WAY_TAGS = ("maxspeed", "lanes", "surface", "smoothness", "oneway", "access",
            "vehicle", "motor_vehicle", "motorcar", "bridge", "tunnel", "junction",
            "maxweight", "maxheight", "maxwidth", "service", "highway")
NODE_TAGS = ("highway", "crossing", "barrier", "amenity", "emergency", "traffic_signals")
RELATION_TAGS = ("type", "restriction", "restriction:conditional", "except")


def scan(path, way_ids=(), node_ids=()):
    """Count all tags; retain bounded selected attributes for referenced IDs."""
    wanted_ways, wanted_nodes = set(way_ids), set(node_ids)
    ways, nodes, restrictions = {}, {}, []
    counts = {kind: Counter() for kind in ("way", "node", "relation")}
    totals = Counter()
    parser = iterparse(path, events=("start", "end"))
    _, root = next(parser)
    for event, elem in parser:
        if event != "end" or elem.tag not in counts:
            continue
        kind = elem.tag
        tags = {t.get("k"): t.get("v") for t in elem.findall("tag") if t.get("k") and t.get("v") is not None}
        totals[kind] += 1
        counts[kind].update(tags.keys())
        identifier = elem.get("id")
        if kind == "way" and identifier in wanted_ways:
            ways[identifier] = {k: tags[k] for k in WAY_TAGS if k in tags}
        elif kind == "node" and identifier in wanted_nodes:
            nodes[identifier] = {k: tags[k] for k in NODE_TAGS if k in tags}
        elif kind == "relation" and tags.get("type", "").startswith("restriction"):
            restrictions.append({"id": identifier, "tags": {k: tags[k] for k in RELATION_TAGS if k in tags},
                                 "members": [dict(m.attrib) for m in elem.findall("member")]})
        elem.clear()
        root.clear()
    return {"ways": ways, "nodes": nodes, "restrictions": restrictions,
            "inventory": {k: {"total": totals[k], "tags": dict(v)} for k,v in counts.items()}}


def way_ids(value):
    return tuple(x for x in str(value or "").split("-") if x.isdecimal())


def segment_tags(ids, ways):
    """Do not collapse mixed or incomplete source ways to a single value."""
    result = {}
    if not ids:
        return result
    for key in WAY_TAGS:
        values = [ways.get(i, {}).get(key) for i in ids]
        present = [v for v in values if v is not None]
        if present:
            result[key] = {"values": sorted(set(present)), "covered": len(present),
                           "total": len(ids)}
    return result


def model_tags(tags):
    """Only short, bounded tag values; no arbitrary descriptions."""
    return {k: {"values": [v[:48] for v in item["values"][:4]],
                "covered": item["covered"], "total": item["total"]}
            for k, item in tags.items() if k in WAY_TAGS}


def load_metadata(path, graph_path, geojson_path):
    """Reject stale sidecars; never silently accept a different network."""
    import hashlib
    import json
    from pathlib import Path

    def digest(file):
        with Path(file).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if (data.get("version") != "1" or
            data.get("graph_sha256") != digest(graph_path) or
            data.get("geojson_sha256") != digest(geojson_path)):
        raise ValueError("Metadata does not match the master network")
    return data
