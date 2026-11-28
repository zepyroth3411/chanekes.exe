"""Small, typed road attribute projection for model coordination."""
from app.services.topology import model_context

ROAD_TYPES = frozenset(("motorway","motorway_link","trunk","trunk_link","primary","primary_link","secondary","secondary_link","tertiary","tertiary_link","residential","living_street","unclassified","service"))
NUMERIC = {"lanes": 30, "maxspeed": 200}
CATEGORICAL = {
    "oneway": {"yes","no","-1","reversible","alternating"},
    "surface": {"asphalt","concrete","paved","unpaved","gravel","dirt","ground","cobblestone","paving_stones"},
    "access": {"yes","no","private","destination","permissive","customers"},
    "motor_vehicle": {"yes","no","private","destination","permissive"},
    "bridge": {"yes","no"}, "tunnel": {"yes","no"},
    "smoothness": {"excellent","good","intermediate","bad","very_bad","horrible","very_horrible","impassable"},
}

def osm_facts(tags):
    result = {}
    for key in (*NUMERIC, *CATEGORICAL):
        item = tags.get(key)
        if not isinstance(item, dict):
            continue
        values = item.get("values", [])
        total, covered = item.get("total"), item.get("covered")
        if type(total) is not int or type(covered) is not int or not 0 < covered <= total:
            continue
        if not isinstance(values, list) or not values:
            continue
        if key in NUMERIC:
            accepted = sorted({int(v) for v in values if isinstance(v,str) and v.isascii() and v.isdecimal() and len(v)<=3 and 0<int(v)<=NUMERIC[key]})
        else:
            accepted = sorted({v for v in values if isinstance(v,str) and v in CATEGORICAL[key]})
        if accepted:
            result[key] = {"values": accepted[:4], "coverage_complete": total==covered,
                           "mixed_or_unparsed": len(accepted)!=1 or len(accepted)!=len(set(str(v) for v in values))}
    return result

def road_facts(item):
    # model_context on both branches is compatible; ignore arbitrary labels and raw OSM attributes.
    clean = {**item, "road_context": {k:v for k,v in item.get("road_context",{}).items() if k not in ("name","osm_attributes")}}
    facts = model_context(clean)
    if facts.get("highway") not in ROAD_TYPES:
        facts["highway"] = "unknown"
    tags = osm_facts(item.get("road_context",{}).get("osm_attributes",{}))
    if tags:
        facts["mapped_attributes"] = tags
    return facts
