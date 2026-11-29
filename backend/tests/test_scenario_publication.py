from uuid import uuid4
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.services import scenario_publication as store

def test_publish_only_computed_preview(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "FILE", tmp_path / "published.json")
    monkeypatch.setattr(store, "PENDING", {})
    monkeypatch.setenv("NEXUS_OPERATOR_TOKEN", "test-operator")
    event, scenario = uuid4(), uuid4()
    stamp = "2026-01-01T00:00:00+00:00"
    monkeypatch.setattr(store, "get_event", lambda _: SimpleNamespace(title="Demo", updated_at=SimpleNamespace(isoformat=lambda: stamp)))
    client = TestClient(app)
    path = f"/published-scenarios/{event}/{scenario}/publish"
    auth = {"Authorization": "Bearer test-operator"}
    assert client.post(path).status_code == 401
    assert client.post(path, headers=auth).status_code == 409
    result = {"event_id": str(event), "scenario_id": str(scenario), "event_revision": stamp,
              "map_geometry": {"type": "FeatureCollection", "features": [{"type": "Feature"}], "omitted": 0},
              "analysis": {"results": []}, "metrics": {"evaluated_directions": 1},
              "report": {"focus_source": "qwen"}, "model_execution": {"generator": {"inference_verified": True}},
              "event_context": {"historical": False}, "notification": {"review_priority": "high"},
              "recommendations": [{"action": "review_detour"}]}
    store.remember(result)
    assert client.get("/published-scenarios").json() == []
    assert client.post(path, headers=auth).status_code == 200
    published = client.get("/published-scenarios").json()
    assert len(published) == 1 and published[0]["verified"] and published[0]["simulation"]
    assert published[0]["title"] == "Demo"
    assert client.post(f"/published-scenarios/{event}/withdraw").status_code == 401
    assert client.post(f"/published-scenarios/{event}/withdraw", headers=auth).status_code == 200
    assert client.get("/published-scenarios").json() == []
