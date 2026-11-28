import pytest
from tools.compare_models import compare


def row():
    return {"case": 0, "changes": {"x": "blocked"}, "seed": 42,
            "baseline": "all_normal", "analysis": {"results": []},
            "decisions": {"recommendations": []}, "report": None,
            "model_decisions": 0, "seconds": {"graph": .001, "decision": 0, "report": 0}}


def test_match():
    result = compare([row()], [row()])
    assert result["graph_mismatches"] == 0
    assert result["reference_latency"]["graph"]["p95_ms"] == 1
    assert result["report_sources"] == {"not_requested": 1}


def test_different_scenario():
    with pytest.raises(ValueError):
        compare([row()], [{**row(), "seed": 9}])


def test_graph_mismatch():
    assert compare([row()], [{**row(), "analysis": {}}])["graph_mismatches"] == 1
