"""Contratos del adaptador: sin decisiones implícitas ni escrituras."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.services import events


class ImpactAdapterTests(unittest.TestCase):
    def setUp(self):
        from app.services.impact_adapter import _cached_segment_ids
        _cached_segment_ids.cache_clear()
        self.addCleanup(_cached_segment_ids.cache_clear)
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.patches = [
            patch.object(events, "DATA_DIR", self.base),
            patch.object(events, "EVENTS_FILE", self.base / "events.json"),
        ]
        for p in self.patches:
            p.start()
        auth = patch.dict("os.environ", {"NEXUS_OPERATOR_TOKEN": "test-only"})
        auth.start()
        self.addCleanup(auth.stop)
        self.client = TestClient(app, headers={"Authorization": "Bearer test-only"})

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def event(self, manual=None, radius=50):
        response = self.client.post("/events", json={
            "title": "Accidente simulado", "source": "simulation",
            "category": "accident", "severity": "high",
            "impact_radius_m": radius,
            "location": {"latitude": 28.633, "longitude": -106.075,
                         "segment_ids": manual or []},
        })
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def graph(self, names):
        return {"edges": [{"segment_id": sid} for sid in names]}

    def test_union_provenance_and_no_writes(self):
        event = self.event(manual=["a", "bad", "b"])
        original = (self.base / "events.json").read_bytes()
        with patch("app.services.impact_adapter.load_master_network",
                   return_value=({}, self.graph(["a", "b", "c"]))), patch(
                   "app.services.impact_adapter.get_affected_segment_ids",
                   return_value=["b", "c", "outside"]):
            result = self.client.get(f"/events/{event['id']}/scenario-candidates")
        self.assertEqual(result.status_code, 200, result.text)
        body = result.json()
        self.assertEqual(body["candidates_total"], 3)
        self.assertEqual(body["invalid_manual_segment_ids"], ["bad"])
        self.assertEqual(body["invalid_spatial_segment_ids"], ["outside"])
        self.assertEqual({x["segment_id"]: x["association"] for x in body["candidates"]},
                         {"a": "manual", "b": "both", "c": "spatial"})
        self.assertEqual(body["selected_changes"], [])
        self.assertEqual({x["effect"] for x in body["scenario_templates"]},
                         {"unchanged", "reduced_capacity", "closed", "restore_access"})
        self.assertEqual((self.base / "events.json").read_bytes(), original)

    def test_more_than_ten_requires_explicit_selection_and_pagination(self):
        event = self.event()
        segments = [f"s{i:02d}" for i in range(15)]
        with patch("app.services.impact_adapter.load_master_network",
                   return_value=({}, self.graph(segments))), patch(
                   "app.services.impact_adapter.get_affected_segment_ids",
                   return_value=segments):
            one = self.client.get(f"/events/{event['id']}/scenario-candidates?limit=10")
            two = self.client.get(f"/events/{event['id']}/scenario-candidates?limit=10&offset=10")
        self.assertEqual(one.json()["status"], "selection_required")
        self.assertEqual(one.json()["candidates_total"], 15)
        self.assertTrue(one.json()["has_more"])
        self.assertEqual(len(one.json()["candidates"]), 10)
        self.assertEqual(len(two.json()["candidates"]), 5)
        self.assertFalse(two.json()["has_more"])
        self.assertEqual(one.json()["selected_changes"], [])

    def test_missing_zero_radius_and_bad_pagination(self):
        self.assertEqual(self.client.get(
            f"/events/{uuid4()}/scenario-candidates").status_code, 404)
        event = self.event(radius=0)
        with patch("app.services.impact_adapter.load_master_network",
                   return_value=({}, self.graph(["a"]))), patch(
                   "app.services.impact_adapter.get_affected_segment_ids") as spatial:
            result = self.client.get(f"/events/{event['id']}/scenario-candidates")
        self.assertEqual(result.json()["status"], "no_segments")
        spatial.assert_not_called()
        self.assertEqual(self.client.get(
            f"/events/{event['id']}/scenario-candidates?limit=201").status_code, 422)
        self.assertEqual(self.client.get(
            f"/events/{event['id']}/scenario-candidates?offset=-1").status_code, 422)

if __name__ == "__main__":
    unittest.main()
