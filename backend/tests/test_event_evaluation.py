"""Integrated event -> candidates -> pure road graph, with no writes or models."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.services import events, observations, roads
from app.services.superintelligence import RoadEngine


def tiny_graph():
    return RoadEngine({
        "nodes": [{"id": x} for x in "abc"],
        "edges": [
            {"u": "a", "v": "b", "segment_id": "x", "length_m": 10},
            {"u": "a", "v": "c", "segment_id": "y", "length_m": 8},
            {"u": "c", "v": "b", "segment_id": "z", "length_m": 8},
        ],
    })


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.patches = [
            patch.object(events, "DATA_DIR", self.dir),
            patch.object(events, "EVENTS_FILE", self.dir / "events.json"),
            patch.object(observations, "DATA_DIR", self.dir),
            patch.object(observations, "OBSERVATIONS_FILE", self.dir / "observations.json"),
            patch.object(roads, "STATUS_FILE", self.dir / "road_status.json"),
        ]
        for p in self.patches:
            p.start()
        auth = patch.dict("os.environ", {"NEXUS_OPERATOR_TOKEN": "test-only", "NEXUS_ENABLE_MODELS": "false"})
        auth.start()
        self.addCleanup(auth.stop)
        self.client = TestClient(app, headers={"Authorization": "Bearer test-only"})
        event = self.client.post("/events", json={
            "title": "Choque simulado", "category": "accident", "severity": "high",
            "source": "simulation",
            "location": {
                "latitude": 28.633, "longitude": -106.075, "segment_ids": [],
            },
        })
        self.assertEqual(event.status_code, 201, event.text)
        self.id = event.json()["id"]
        revision = patch('app.services.event_evaluation.graph_revision', return_value='test-graph')
        revision.start()
        self.addCleanup(revision.stop)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def payload(self, effect="closed"):
        return {
            "scenario_id": "demo-x",
            "changes": [{"segment_id": "x", "effect": effect}],
            "baseline": {},
            "congestion_factor": 2,
        }

    def test_closed_segment_produces_detour_without_mutating_event(self):
        original = (self.dir / "events.json").read_bytes()
        with patch("app.services.event_evaluation.collect_event_candidates",
                   return_value=(["x", "y", "z"], set(), set(), [])), patch(
                   "app.services.event_evaluation.get_engine", return_value=tiny_graph()):
            result = self.client.post(f"/events/{self.id}/evaluate", json=self.payload())
        self.assertEqual(result.status_code, 200, result.text)
        body = result.json()
        self.assertEqual(body["event_id"], self.id)
        self.assertEqual(body["analysis"]["results"][0]["after"]["segment_ids"], ["y", "z"])
        self.assertEqual(body["metric_type"], "weighted_distance_cost")
        self.assertEqual(body["decision_source"], "rules")
        self.assertFalse(body["persisted"])
        self.assertEqual((self.dir / "events.json").read_bytes(), original)

    def test_model_summary_and_fallback(self):
        with patch.dict("os.environ", {"NEXUS_ENABLE_MODELS": "true",
                   "NEXUS_GENERATOR_URL": "http://localhost:11434/api/generate",
                   "NEXUS_DECISION_URL": ""}), patch(
                   "app.services.event_evaluation.collect_event_candidates",
                   return_value=(["x"], set(), set(), [])), patch(
                   "app.services.event_evaluation.get_engine", return_value=tiny_graph()), patch(
                   "app.services.grounded_report.generate_focus", return_value={"focus": "reported_severity"}) as generate:
            disabled = self.client.post(f"/events/{self.id}/evaluate", json=self.payload())
            self.assertEqual(disabled.status_code, 200, disabled.text)
            self.assertEqual(disabled.json()["model_execution"]["generator"]["status"], "not_requested")
            generate.assert_not_called()
            payload = {**self.payload(), "use_models": True}
            with patch.dict("os.environ", {"NEXUS_ENABLE_MODELS": "false"}):
                blocked = self.client.post(f"/events/{self.id}/evaluate", json=payload)
                self.assertEqual(blocked.status_code, 200, blocked.text)
                self.assertEqual(blocked.json()["model_execution"]["generator"]["status"], "not_requested")
                generate.assert_not_called()
            result = self.client.post(f"/events/{self.id}/evaluate", json=payload)
            self.assertEqual(result.status_code, 200, result.text)
            body = result.json()
            self.assertEqual(body["report"]["source"], "qwen")
            self.assertEqual(body["report"]["rendering"], "grounded_templates_v1")
            self.assertEqual(body["report"]["focus_source"], "qwen")
            self.assertTrue(body["model_inference_verified"])
            self.assertEqual(body["decision_source"], "rules")
            self.assertFalse(body["notification"]["delivery_allowed"])
            generate.side_effect = OSError("offline")
            result = self.client.post(f"/events/{self.id}/evaluate", json=payload)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["report"]["source"], "rules")
            self.assertFalse(result.json()["model_inference_verified"])

    def test_unchanged_keeps_non_normal_baseline(self):
        payload = {**self.payload("unchanged"), "baseline": {"x": "blocked"}}
        with patch("app.services.event_evaluation.collect_event_candidates",
                   return_value=(["x"], set(), set(), [])), patch(
                   "app.services.event_evaluation.get_engine", return_value=tiny_graph()):
            result = self.client.post(f"/events/{self.id}/evaluate", json=payload)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["analysis"]["results"][0]["new_status"], "blocked")

    def test_global_baseline_blocks_external_detour(self):
        payload = {**self.payload(), "baseline": {"y": "blocked"}}
        with patch("app.services.event_evaluation.collect_event_candidates",
                   return_value=(["x"], set(), set(), [])), patch(
                   "app.services.event_evaluation.get_engine", return_value=tiny_graph()):
            result = self.client.post(f"/events/{self.id}/evaluate", json=payload)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertIsNone(result.json()["analysis"]["results"][0]["after"])

    def test_explicit_restoration(self):
        payload = {**self.payload("restore_access"), "baseline": {"x": "blocked", "y": "blocked"}}
        with patch("app.services.event_evaluation.collect_event_candidates",
                   return_value=(["x"], set(), set(), [])), patch(
                   "app.services.event_evaluation.get_engine", return_value=tiny_graph()):
            result = self.client.post(f"/events/{self.id}/evaluate", json=payload)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertTrue(result.json()["analysis"]["results"][0]["recovered_connection"])

    def test_scope_validation_and_missing(self):
        with patch("app.services.event_evaluation.collect_event_candidates",
                   return_value=(["x"], set(), set(), [])):
            outside = self.client.post(f"/events/{self.id}/evaluate",
                json={**self.payload(), "changes": [{"segment_id": "nope", "effect": "closed"}]})
        self.assertEqual(outside.status_code, 422)
        self.assertEqual(self.client.post(f"/events/{uuid4()}/evaluate",
            json=self.payload()).status_code, 404)

    def test_four_sources_and_no_writes(self):
        from datetime import datetime, timezone
        for source in ("camera", "sensor", "citizen", "news"):
            response = self.client.post(f"/events/{self.id}/observations", json={
                "source_type": source, "source_reference": f"demo-{source}",
                "observed_at": datetime.now(timezone.utc).isoformat(),
                "summary": "Posible cierre simulado"})
            self.assertEqual(response.status_code, 201, response.text)
        (self.dir / "road_status.json").write_text('{"x":{"status":"blocked"}}')
        before = {p.name: p.read_bytes() for p in self.dir.iterdir()}
        with patch("app.services.event_evaluation.collect_event_candidates",
                   return_value=(["x"], set(), set(), [])), patch(
                   "app.services.event_evaluation.get_engine", return_value=tiny_graph()):
            result = self.client.post(f"/events/{self.id}/evaluate", json=self.payload())
        self.assertEqual(result.status_code, 200, result.text)
        context = result.json()["event_context"]
        self.assertEqual(context["source_counts"], {"camera":1,"sensor":1,"citizen":1,"news":1})
        self.assertEqual(context["verification_status"], "unverified")
        self.assertEqual(context["observation_text_mentions"]["closure_mention"], 4)
        self.assertEqual(result.json()["analysis"]["baseline_states"], {})
        self.assertEqual({p.name: p.read_bytes() for p in self.dir.iterdir()}, before)

    def test_insufficient_data(self):
        with patch("app.services.event_evaluation.collect_event_candidates",
                   return_value=([], set(), set(), [])):
            self.assertEqual(self.client.post(f"/events/{self.id}/evaluate", json=self.payload()).status_code, 409)

    def test_resolved_and_historical(self):
        self.client.patch(f"/events/{self.id}/resolve")
        with patch("app.services.event_evaluation.collect_event_candidates",
                   return_value=(["x"], set(), set(), [])), patch(
                   "app.services.event_evaluation.get_engine", return_value=tiny_graph()):
            self.assertEqual(self.client.post(f"/events/{self.id}/evaluate", json=self.payload()).status_code, 409)
            result = self.client.post(f"/events/{self.id}/evaluate", json={**self.payload(), "historical": True})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertTrue(result.json()["event_context"]["historical"])

    def test_saturation(self):
        from app.routes.event_evaluation import _SLOT
        self.assertTrue(_SLOT.acquire(blocking=False))
        try:
            self.assertEqual(self.client.post(f"/events/{self.id}/evaluate", json=self.payload()).status_code, 429)
        finally:
            _SLOT.release()

    def test_bad_request_validation(self):
        self.assertEqual(self.client.post(f"/events/{self.id}/evaluate",
            json={**self.payload(), "changes": []}).status_code, 422)
        self.assertEqual(self.client.post(f"/events/{self.id}/evaluate",
            json={**self.payload(), "congestion_factor": 11}).status_code, 422)
        self.assertEqual(self.client.post(f"/events/{self.id}/evaluate",
            json={**self.payload(), "changes": [
                {"segment_id": "x", "effect": "closed"},
                {"segment_id": "x", "effect": "closed"},
            ]}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
