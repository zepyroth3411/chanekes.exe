import pytest
from tools.review_reports import RUBRIC, review_rows, score


def graded(value="4", critical="no"):
    return {"source": "qwen", **dict.fromkeys(RUBRIC, value), "critical_error": critical}


def test_perfect_score():
    assert score(graded()) == 100


def test_partial_score():
    assert score(graded("2")) == 50


def test_critical_error():
    assert score(graded(critical="yes")) == 0


def test_missing_review():
    assert score(graded("")) is None
    assert score(graded(critical="")) is None
    assert score({**graded(), "source": "not_requested"}) is None


def test_invalid_score():
    with pytest.raises(ValueError):
        score(graded("5"))


def test_review_facts():
    rows = [{"case": 0, "analysis": {"results": [
        {"lost_connection": True, "after": None, "impact": "high"}
    ]}, "decisions": {"recommendations": [{"action": "review_access"}]},
        "report": {"source": "qwen", "summary": "Escenario simulado."}}]
    row = next(review_rows(rows))
    assert row["lost_connections"] == 1
    assert row["no_route_after"] == 1
    assert row["summary"] == "Escenario simulado."
    assert score(row) is None
