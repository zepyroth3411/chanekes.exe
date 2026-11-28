"""Contrato de observaciones: fuentes, compatibilidad y persistencia."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.observations import ObservationCreate
from app.services import observations as storage
from app.services import events as events_storage


class SimulatedObservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.patches = [
            patch.object(events_storage, "DATA_DIR", self.base),
            patch.object(events_storage, "EVENTS_FILE", self.base / "events.json"),
            patch.object(storage, "DATA_DIR", self.base),
            patch.object(storage, "OBSERVATIONS_FILE", self.base / "observations.json"),
        ]
        for item in self.patches:
            item.start()
        auth = patch.dict("os.environ", {"NEXUS_OPERATOR_TOKEN": "test-only"})
        auth.start()
        self.addCleanup(auth.stop)
        self.client = TestClient(app, headers={"Authorization": "Bearer test-only"})
        result = self.client.post("/events", json={
            "title": "Accidente simulado",
            "category": "accident", "severity": "high", "source": "simulation",
            "location": {"latitude": 28.633, "longitude": -106.075, "segment_ids": []},
        })
        self.assertEqual(result.status_code, 201, result.text)
        self.event_id = result.json()["id"]
        self.original_event = self.client.get(f"/events/{self.event_id}").json()

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.tmp.cleanup()

    def observation(self, source: str) -> dict:
        return {
            "source_type": source,
            "source_reference": f"demo-{source}-001",
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "summary": f"Señal simulada proveniente de {source}",
        }

    def test_four_sources_attached_to_one_event_without_mutating_it(self):
        for source in ("camera", "sensor", "citizen", "news"):
            response = self.client.post(
                f"/events/{self.event_id}/observations", json=self.observation(source)
            )
            self.assertEqual(response.status_code, 201, response.text)
            self.assertEqual(response.json()["data_mode"], "simulation")
            self.assertEqual(response.json()["verification_status"], "unverified")
        result = self.client.get(f"/events/{self.event_id}/observations")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(len(result.json()), 4)
        self.assertEqual(
            {item["source_type"] for item in result.json()},
            {"camera", "sensor", "citizen", "news"},
        )
        self.assertEqual(self.client.get(f"/events/{self.event_id}").json(), self.original_event)
        self.assertEqual(len(json.loads((self.base / "events.json").read_text())), 1)
        self.assertEqual(len(json.loads((self.base / "observations.json").read_text())), 4)

    def test_validation_and_missing_event(self):
        missing = str(uuid4())
        self.assertEqual(self.client.get(f"/events/{missing}/observations").status_code, 404)
        self.assertEqual(self.client.post(
            f"/events/{missing}/observations", json=self.observation("camera")
        ).status_code, 404)
        self.assertEqual(self.client.post(
            f"/events/{self.event_id}/observations", json=self.observation("drone")
        ).status_code, 422)
        naive = {**self.observation("camera"), "observed_at": "2026-11-28T12:00:00"}
        self.assertEqual(self.client.post(
            f"/events/{self.event_id}/observations", json=naive
        ).status_code, 422)
        spoofed = {**self.observation("sensor"), "verification_status": "corroborated"}
        self.assertEqual(self.client.post(
            f"/events/{self.event_id}/observations", json=spoofed
        ).status_code, 422)
        self.assertEqual(self.client.get(f"/events/{self.event_id}/observations").json(), [])

    def test_optional_location_and_persistent_readback(self):
        payload = {**self.observation("news"), "location": None}
        self.assertEqual(self.client.post(
            f"/events/{self.event_id}/observations", json=payload
        ).status_code, 201)
        self.assertIsNone(storage.list_for_event(__import__("uuid").UUID(self.event_id))[0].location)

    def test_data_mode_and_verification_not_in_client_input(self):
        with self.assertRaises(ValueError):
            ObservationCreate.model_validate({
                **self.observation("citizen"), "data_mode": "observed"
            })


if __name__ == "__main__":
    unittest.main()
