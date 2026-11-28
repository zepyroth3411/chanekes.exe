"""Bounded directed graph contract, using tiny fixtures rather than the master network."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.main import app
from app.services import vehicle_network as service


class VehicleNetworkTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.nodes = {
            "nodes": [
                {"id": "1", "lon": -106.075, "lat": 28.633},
                {"id": "2", "lon": -106.074, "lat": 28.633},
                {"id": "3", "lon": -106.073, "lat": 28.633},
            ],
            "edges": [
                {"u": "2", "v": "1", "segment_id": "oneway", "length_m": 100},
                {"u": "2", "v": "3", "segment_id": "next", "length_m": 100},
            ],
        }
        self.geojson = {"features": [
            {"properties": {"segment_id": "oneway"},
             "geometry": {"type": "LineString", "coordinates": [
                 [-106.075, 28.633], [-106.0745, 28.633], [-106.074, 28.633]]}},
            {"properties": {"segment_id": "next"},
             "geometry": {"type": "LineString", "coordinates": [
                 [-106.074, 28.633], [-106.073, 28.633]]}},
        ]}
        service._indexed_graph.cache_clear()

    def tearDown(self):
        service._indexed_graph.cache_clear()

    def query(self, **kwargs):
        return self.client.get("/roads/vehicle-network", params={
            "west": -106.08, "south": 28.63, "east": -106.07, "north": 28.64, **kwargs,
        })

    def test_reverses_geometry_to_match_directed_edge(self):
        with patch.object(service, "load_master_network",
                          return_value=(self.geojson, self.nodes)):
            result = self.query()
        self.assertEqual(result.status_code, 200, result.text)
        payload = result.json()
        self.assertEqual(payload["edge_count"], 2)
        edge = payload["edges"][0]
        self.assertEqual((edge["u"], edge["v"]), ("2", "1"))
        self.assertEqual(edge["coordinates"][0], [-106.074, 28.633])
        self.assertEqual(edge["coordinates"][-1], [-106.075, 28.633])
        self.assertFalse(edge["geometry_approximate"])

    def test_small_viewport_does_not_invent_connectivity(self):
        with patch.object(service, "load_master_network",
                          return_value=(self.geojson, self.nodes)):
            result = self.query(west=-106.0742, east=-106.0728)
        self.assertEqual(result.status_code, 200)
        self.assertEqual([x["segment_id"] for x in result.json()["edges"]], ["next"])

    def test_invalid_viewport_is_rejected(self):
        self.assertEqual(self.query(west=-106.2).status_code, 422)
        self.assertEqual(self.query(west=-106.07, east=-106.08).status_code, 422)

    def test_dense_network_is_rejected_not_truncated(self):
        nodes = {"1": [-106.075, 28.633], "2": [-106.074, 28.633]}
        huge = [{"u": "1", "v": "2", "segment_id": str(i), "length_m": 20}
                for i in range(service.MAX_EDGES + 1)]
        with patch.object(service, "_indexed_graph", return_value=(nodes, huge, {})):
            result = self.query()
        self.assertEqual(result.status_code, 422)


if __name__ == "__main__":
    unittest.main()
