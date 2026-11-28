from tools.evaluate_specialization import evaluate

def test_regression_suite(monkeypatch):
    monkeypatch.setenv("NEXUS_DECISION_URL","http://localhost:11435/api/decide")
    monkeypatch.setenv("NEXUS_GENERATOR_URL","http://localhost:11434/api/generate")
    result=evaluate()
    assert result["passed"]==result["cases"]==8
    assert result["provider_status_counts"]=={"decision":{"not_requested":8},"generator":{"not_requested":8}}
