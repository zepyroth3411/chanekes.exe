import json
import hashlib
import pytest
from app.services.osm_metadata import scan, way_ids, segment_tags, load_metadata
from app.services.superintelligence import RoadEngine
from app.services.topology import model_context


def test_source_inventory(tmp_path):
    path = tmp_path / "map.osm"
    path.write_text("""<osm version="0.6"><node id="1"><tag k="highway" v="traffic_signals"/></node>
    <way id="10"><nd ref="1"/><tag k="maxspeed" v="40"/><tag k="lanes" v="2"/></way>
    <way id="11"><tag k="maxspeed" v="60"/></way>
    <relation id="12"><member type="way" ref="10" role="from"/>
    <tag k="type" v="restriction"/><tag k="restriction" v="no_left_turn"/></relation></osm>""")
    raw = scan(path, {"10", "11"}, {"1"})
    assert raw["inventory"]["way"]["total"] == 2
    assert raw["nodes"]["1"]["highway"] == "traffic_signals"
    assert raw["restrictions"][0]["members"][0]["ref"] == "10"
    tags = segment_tags(way_ids("10-11"), raw["ways"])
    assert tags["maxspeed"] == {"values": ["40", "60"], "covered": 2, "total": 2}
    assert tags["lanes"]["covered"] == 1


def test_optional_context():
    graph = {"nodes": [{"id": "1"}, {"id": "2"}],
             "edges": [{"u": "1", "v": "2", "segment_id": "x", "length_m": 10}]}
    metadata = {"segments": {"x": {"lanes": {"values": ["2"], "covered": 1, "total": 1}}},
                "nodes": {"1": {"highway": "traffic_signals"}}}
    plain = RoadEngine(graph).evaluate({"x": "blocked"}, {})
    rich = RoadEngine(graph, metadata=metadata).evaluate({"x": "blocked"}, {})
    a, b = plain["results"][0], rich["results"][0]
    assert a["before"] == b["before"] and a["after"] == b["after"]
    assert b["road_context"]["origin_osm_tags"]["highway"] == "traffic_signals"
    assert model_context(b)["osm_attributes"]["lanes"]["values"] == ["2"]


def test_mismatched_network(tmp_path):
    graph, geo, side = (tmp_path / name for name in ("graph", "geo", "side"))
    graph.write_bytes(b"graph")
    geo.write_bytes(b"geo")
    side.write_text(json.dumps({"version": "1",
        "graph_sha256": hashlib.sha256(b"graph").hexdigest(),
        "geojson_sha256": hashlib.sha256(b"geo").hexdigest()}))
    assert load_metadata(side, graph, geo)["version"] == "1"
    graph.write_bytes(b"changed")
    with pytest.raises(ValueError):
        load_metadata(side, graph, geo)
