from tools.evaluate_models import cases, evaluate
from app.services.superintelligence import RoadEngine


def sample():
    return RoadEngine({
        "nodes": [{"id": "a"}, {"id": "b"}, {"id": "c"}],
        "edges": [
            {"u": "a", "v": "b", "segment_id": "x", "length_m": 10},
            {"u": "b", "v": "c", "segment_id": "y", "length_m": 20},
        ],
    })


def test_reproducible():
    engine = sample()
    first = list(cases(engine, 12, 42))
    assert first == list(cases(engine, 12, 42))
    assert len(first) == 12
    assert len(first[3]) == 2


def test_baseline():
    rows = list(evaluate(sample(), 4, 42, False))
    assert len(rows) == 4
    for row in rows:
        assert row["synthetic"] is True
        assert row["analysis"]["persisted"] is False
        assert row["rules"] == row["decisions"]
        assert row["report"] is None
        assert row["model_decisions"] == 0


def test_stress_suite():
    rows = list(evaluate(sample(), 12, 42, False, "stress"))
    assert len(rows) == 5
    assert rows[1]["analysis"]["results"][0]["lost_connection"] is True
    reopened = rows[3]["analysis"]["results"][0]
    assert reopened["before"] is None and reopened["after"] is not None
    assert rows[4]["analysis"]["results"][0]["impact"] == "unknown"
    assert all(not r["analysis"]["persisted"] for r in rows)
