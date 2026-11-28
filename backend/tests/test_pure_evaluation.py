import pytest
from app.services.superintelligence import RoadEngine, UnknownSegment


def engine():
    return RoadEngine({"nodes": [{"id": n} for n in "abc"], "edges": [
        {"u": "a", "v": "b", "segment_id": "x", "length_m": 10},
        {"u": "a", "v": "c", "segment_id": "y", "length_m": 8},
        {"u": "c", "v": "b", "segment_id": "z", "length_m": 8},
    ]})


def test_explicit_baseline():
    road = engine()
    base = {"y": "blocked"}
    changes = {"x": "blocked"}
    result = road.evaluate(changes, base, 2)
    assert result["baseline"] == "explicit_states"
    assert result["baseline_states"] == base
    assert result["metric_type"] == "weighted_distance_cost"
    assert result["results"][0]["lost_connection"]
    assert not result["persisted"]
    assert base == {"y": "blocked"} and changes == {"x": "blocked"}
    assert road.evaluate(changes, {}, 2)["results"][0]["after"]["distance_m"] == 16
    assert road.evaluate(changes, base, 2) == result


def test_order_is_stable():
    road = engine()
    assert road.evaluate({"x": "blocked", "y": "normal"}, {}) == road.evaluate({"y": "normal", "x": "blocked"}, {})


@pytest.mark.parametrize("changes,baseline,factor,error", [
    ({}, {}, 2, ValueError),
    ({"x": "invalid"}, {}, 2, ValueError),
    ({"x": "blocked"}, {"y": "invalid"}, 2, ValueError),
    ({"missing": "blocked"}, {}, 2, UnknownSegment),
    ({"x": "blocked"}, {"missing": "normal"}, 2, UnknownSegment),
    ({"x": "blocked"}, {}, float("nan"), ValueError),
    ({"x": "blocked"}, {}, 11, ValueError),
])
def test_invalid_inputs(changes, baseline, factor, error):
    with pytest.raises(error):
        engine().evaluate(changes, baseline, factor)


def test_budget_expires_without_result():
    from app.services.superintelligence import EvaluationBudgetExceeded
    with pytest.raises(EvaluationBudgetExceeded):
        engine().evaluate({"x": "blocked"}, {}, deadline=0)
