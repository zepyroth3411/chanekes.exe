import io
import json
import pytest
from app.services import grounded_report, generator
from app.services.scenario_intelligence import coordinate
from tools.evaluate_specialization import fixtures

@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setenv("NEXUS_GENERATOR_URL","http://localhost:11434/api/generate")
    monkeypatch.delenv("NEXUS_DECISION_URL",raising=False)

def test_wire_schema(monkeypatch):
    def open_response(request,timeout):
        payload=json.loads(request.data)
        assert payload["options"]["num_thread"] == 4
        assert payload["options"]["num_ctx"] == 4096
        assert payload["keep_alive"] == "30m"
        assert timeout==30 and payload["think"] is False and payload["stream"] is False
        assert payload["format"]["properties"]["focus"]["enum"]==["temporal_review"]
        return io.BytesIO(json.dumps({"model":generator.MODEL,"done":True,
            "response":json.dumps({"focus":"temporal_review"})}).encode())
    monkeypatch.setattr(grounded_report,"urlopen",open_response)
    assert grounded_report.generate_focus({"focus_options":{"temporal_review":"review"}},"http://localhost:11434/api/generate")=={"focus":"temporal_review"}

@pytest.mark.parametrize("case,required",[
    ("detour","grado medio"),("external_baseline","Se pierde conectividad"),
    ("recovery","no implica reapertura física"),("preexisting_loss","no es una pérdida nueva"),
    ("stale","vigencia temporal"),("critical","gravedad reportada crítica"),
    ("conflicting_sources","discrepancias espaciales"),("negated_text","no acreditan cierres")])
def test_mandatory_facts_survive_focus(case,required):
    name,analysis,context,_,_=next(row for row in fixtures() if row[0]==case)
    result=coordinate(analysis,context,use_models=True,runner=lambda facts,*a:{"focus":"reported_severity"})
    report=result["report"]
    assert report["source"]=="qwen" and report["rendering"]=="grounded_templates_v1"
    assert report["focus_source"]=="qwen"
    for text in (report["summary"],report["computed_summary"]):
        assert required in text
        assert "No mide flujo" in text
        assert "Observaciones válidas no verificadas: 4" in text

@pytest.mark.parametrize("invalid",[
    {"focus":"invented"}, {"focus":"no_route_after"}, {"focus":"reported_severity","summary":"flujo normal"},
    {"focus":["reported_severity"]}, "Escenario simulado con flujo normal", None])
def test_invalid_model_content_never_displayed(invalid):
    _,analysis,context,_,_=next(fixtures())
    result=coordinate(analysis,context,use_models=True,runner=lambda *a:invalid)
    report=result["report"]
    assert report["source"]=="rules" and report["summary"]==report["computed_summary"]
    assert report["execution"]["reason"]=="invalid_focus"
    assert "flujo normal" not in report["summary"]

def test_focus_can_change_order_without_changing_actions():
    _,analysis,context,_,_=next(fixtures())
    base=coordinate(analysis,context)
    result=coordinate(analysis,context,use_models=True,runner=lambda *a:{"focus":"reported_severity"})
    assert result["recommendations"]==base["recommendations"]
    assert result["notification"]==base["notification"]
    assert result["report"]["summary"]!=base["report"]["summary"]
