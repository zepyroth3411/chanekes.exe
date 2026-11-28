"""Pruebas de compatibilidad de atribución y sesiones activas."""
from __future__ import annotations

import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from app.main import app
from app.routes import presence
from app.schemas.events import EventCreate


class VisitorTests(unittest.TestCase):
    def setUp(self):
        with presence._LOCK:
            presence._ACTIVE.clear()
        self.client = TestClient(app)

    def tearDown(self):
        with presence._LOCK:
            presence._ACTIVE.clear()

    def test_multiple_visitors_and_expiry(self):
        one, two = str(uuid4()), str(uuid4())
        self.assertEqual(self.client.post("/presence", json={"visitor_id": one}).json()["online"], 1)
        self.assertEqual(self.client.post("/presence", json={"visitor_id": one}).json()["online"], 1)
        self.assertEqual(self.client.post("/presence", json={"visitor_id": two}).json()["online"], 2)
        self.assertEqual(self.client.get("/presence").json()["online"], 2)
        with patch.object(presence.time, "monotonic", return_value=1e14):
            self.assertEqual(self.client.get("/presence").json()["online"], 0)

    def test_reporter_name_validated_and_optional(self):
        payload = {
            "title": "Reporte de prueba", "category": "flood", "severity": "low",
            "location": {"latitude": 28.633, "longitude": -106.075, "segment_ids": []},
        }
        self.assertIsNone(EventCreate.model_validate(payload).reporter_name)
        self.assertEqual(EventCreate.model_validate({**payload, "reporter_name": "María"}).reporter_name, "María")
        self.assertEqual(self.client.post("/presence", json={"visitor_id": "fake"}).status_code, 422)
        with self.assertRaises(ValueError):
            EventCreate.model_validate({**payload, "reporter_name": "<script>"})
