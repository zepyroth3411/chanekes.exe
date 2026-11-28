"""Tests de contrato: datos antiguos, persistencia y endpoint sin tocar datos reales."""
from __future__ import annotations

import json
import tempfile
from uuid import uuid4
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.events import EventCreate, UrbanEvent
from app.services import events as service


class EventTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.events_path = Path(self.tmp.name) / "events.json"
        self.path_patch = patch.object(service, "EVENTS_FILE", self.events_path)
        self.dir_patch = patch.object(service, "DATA_DIR", Path(self.tmp.name))
        self.path_patch.start()
        self.dir_patch.start()
        self.client = TestClient(app)
        with service._EVENTS_LOCK:
            service._PUBLIC_REPORTS.clear()
            service._GLOBAL_REPORTS.clear()
        self.payload = {
            "title": "Accidente de prueba",
            "category": "accident",
            "severity": "high",
            "source": "simulation",
            "impact_radius_m": 100,
            "location": {
                "latitude": 28.638081841591912,
                "longitude": -106.09266593651175,
                "segment_ids": ["segmento-manual"],
            },
        }

    def tearDown(self):
        self.path_patch.stop()
        self.dir_patch.stop()
        self.tmp.cleanup()

    def test_create_list_resolve(self):
        created = self.client.post("/events", json=self.payload)
        self.assertEqual(created.status_code, 201)
        body = created.json()
        self.assertEqual(body["impact_radius_m"], 100)
        self.assertEqual(self.client.get("/events?status=active").json()[0]["id"], body["id"])
        resolved = self.client.patch(f"/events/{body['id']}/resolve")
        self.assertEqual(resolved.status_code, 200)
        self.assertEqual(resolved.json()["status"], "resolved")
        self.assertEqual(self.client.get("/events?status=active").json(), [])
        self.assertEqual(len(json.loads(self.events_path.read_text(encoding="utf-8"))), 1)

    def test_legacy_defaults_to_zero_radius(self):
        event = EventCreate.model_validate({k: v for k, v in self.payload.items() if k != "impact_radius_m"})
        self.assertEqual(event.impact_radius_m, 0)
        created = service.create_event(event)
        serialized = created.model_dump(mode="json")
        serialized.pop("impact_radius_m")
        legacy = UrbanEvent.model_validate(serialized)
        self.assertEqual(legacy.impact_radius_m, 0)

    def test_impact_uses_spatial_calculation_without_mutating_event(self):
        created = self.client.post("/events", json=self.payload).json()
        with patch("app.routes.events.get_affected_segment_ids", return_value=["otro-segmento", "segmento-manual"]):
            response = self.client.post(f"/events/{created['id']}/impact")
        self.assertEqual(response.status_code, 200)
        impact = response.json()
        self.assertEqual(impact["affected_count"], 2)
        self.assertEqual(impact["manual_segment_ids"], ["segmento-manual"])
        self.assertEqual(self.client.get(f"/events/{created['id']}").json()["status"], "active")

    def test_public_report_has_name_and_limited_quota(self):
        visitor = str(uuid4())
        payload = {**self.payload, "reporter_name": "Brandon", "visitor_id": visitor}
        for _ in range(3):
            result = self.client.post("/events/public", json=payload)
            self.assertEqual(result.status_code, 201, result.text)
            self.assertEqual(result.json()["reporter_name"], "Brandon")
        fourth = self.client.post("/events/public", json=payload)
        self.assertEqual(fourth.status_code, 429)
        self.assertEqual(len(self.client.get("/events").json()), 3)
        another = self.client.post("/events/public", json={**payload, "visitor_id": str(uuid4())})
        self.assertEqual(another.status_code, 201)

    def test_public_report_requires_name_and_simulation(self):
        visitor = str(uuid4())
        payload = {**self.payload, "visitor_id": visitor}
        self.assertEqual(self.client.post("/events/public", json=payload).status_code, 422)
        external = {**payload, "reporter_name": "Visitante", "source": "external"}
        self.assertEqual(self.client.post("/events/public", json=external).status_code, 422)

    def test_reject_invalid_radius(self):
        invalid = {**self.payload, "impact_radius_m": 1001}
        self.assertEqual(self.client.post("/events", json=invalid).status_code, 422)


if __name__ == "__main__":
    unittest.main()
