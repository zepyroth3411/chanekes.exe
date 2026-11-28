from app.services.superintelligence import RoadEngine, suggest
from app.services.topology import model_context
from app.services.generator import report


def engine():
    graph = {"nodes": [{"id": n, "lon": -106.0, "lat": 28.0} for n in "abc"],
             "edges": [
                 {"u": "a", "v": "b", "segment_id": "x", "length_m": 10},
                 {"u": "b", "v": "a", "segment_id": "x", "length_m": 10},
                 {"u": "b", "v": "c", "segment_id": "y", "length_m": 20}]}
    features = [{"properties": {"segment_id": "x", "name": "Calle ejemplo",
                                "highway": "primary", "length_m": 10}}]
    return RoadEngine(graph, features)


def test_context():
    row = engine().simulate({"x": "congested"}, 1, {})["results"][0]
    context = row["road_context"]
    assert context["name"] == "Calle ejemplo"
    assert context["weak_bridge"] is True
    assert context["target_cut_node"] is True
    assert context["reverse_connection"] is True
    assert context["origin_coordinates"] == [-106.0, 28.0]
    assert row["cost_change_pct"] == 0


def test_structural_recommendation():
    result = engine().simulate({"x": "congested"}, 1, {})
    assert suggest(result)["recommendations"][0]["action"] == "review_detour"


def test_recovery():
    row = engine().simulate({"y": "normal"}, 2, {"y": {"status": "blocked"}})["results"][0]
    assert row["recovered_connection"]
    assert row["previous_status"] == "blocked"
    assert model_context(row)["after_distance_m"] == 20


def test_generator_context(monkeypatch):
    monkeypatch.setenv("NEXUS_GENERATOR_URL", "http://localhost:11434/api/generate")
    result = engine().simulate({"x": "blocked"}, 2, {})
    def runner(facts, endpoint):
        assert facts["road_details"][0]["name"] == "Calle ejemplo"
        assert facts["road_details"][0]["after_distance_m"] is None
        return "Escenario simulado."
    assert report(result, suggest(result), runner)["source"] == "qwen"


def test_parallel_segments():
    graph = {"nodes": [{"id": n} for n in "ab"], "edges": [
        {"u": "a", "v": "b", "segment_id": sid, "length_m": 10} for sid in ("x", "y")]}
    row = RoadEngine(graph).simulate({"x": "blocked"}, 2, {})["results"][0]
    assert not row["road_context"]["weak_bridge"]
    assert row["road_context"]["parallel_segment_count"] == 2
    assert row["after"] is not None
