"""
Unit and Integration Tests for FastAPI Endpoints
"""

import unittest
from fastapi.testclient import TestClient

from backend.api.main import app


class TestFastAPIEndpoints(unittest.TestCase):
    """Test suite for FastAPI REST endpoints."""

    def setUp(self):
        self.client = TestClient(app)

    def test_root_endpoint(self):
        """Verifies root endpoint returns service info."""
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["service"], "DynamiVest API")
        self.assertEqual(data["status"], "ONLINE")

    def test_health_endpoint(self):
        """Verifies health endpoint reports database and service status."""
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("status", data)
        self.assertIn("companies_registered", data)
        self.assertGreater(data["companies_registered"], 0)

    def test_company_analysis_invalid_ticker(self):
        """Verifies 400 response for invalid ticker."""
        response = self.client.post(
            "/api/v1/analysis/company",
            json={"symbol": "NONEXISTENT_TICKER_123"},
        )
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertIn("detail", data)

    def test_company_analysis_valid_ticker(self):
        """Verifies company analysis endpoint executes or returns cached report for TCS."""
        response = self.client.post(
            "/api/v1/analysis/company",
            json={"symbol": "TCS", "force_refresh": False},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertIn("run_id", data)
        self.assertIsNotNone(data["data"])

    def test_portfolio_construct_endpoint(self):
        """Verifies portfolio construction endpoint."""
        payload = {
            "candidate_symbols": ["TCS", "RELIANCE", "ITC"],
            "total_capital": 750_000.0,
            "objective": "MAX_SHARPE",
            "min_weight": 0.05,
            "max_weight": 0.50,
            "cash_buffer_weight": 0.05,
        }
        response = self.client.post("/api/v1/portfolio/construct", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["data"]["total_capital"], 750_000.0)
        self.assertIn("allocations", data["data"])

    def test_portfolio_evaluate_endpoint(self):
        """Verifies portfolio evaluation endpoint."""
        payload = {
            "holdings": {"TCS": 0.50, "RELIANCE": 0.50},
            "total_capital": 500_000.0,
            "benchmark_symbol": "NIFTY 50",
        }
        response = self.client.post("/api/v1/portfolio/evaluate", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertIn("sharpe_ratio", data["data"])
        self.assertIn("cagr_annual_return", data["data"])

    def test_portfolio_rebalance_endpoint(self):
        """Verifies portfolio rebalancing endpoint."""
        payload = {
            "holdings": {"TCS": 0.60, "RELIANCE": 0.40},
            "total_portfolio_value": 1_000_000.0,
            "min_weight": 0.05,
            "max_weight": 0.50,
            "cash_buffer_weight": 0.05,
        }
        response = self.client.post("/api/v1/portfolio/rebalance", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["success"])
        self.assertIn("accounting_discrepancy", data["data"])
        self.assertAlmostEqual(data["data"]["accounting_discrepancy"], 0.0, places=2)

    def test_run_status_lookup(self):
        """Verifies retrieving a previous run by run_id."""
        # 1. Trigger an evaluation to get a valid run_id
        eval_resp = self.client.post(
            "/api/v1/portfolio/evaluate",
            json={"holdings": {"TCS": 0.50, "RELIANCE": 0.50}},
        )
        run_id = eval_resp.json()["run_id"]

        # 2. Look up the run
        lookup_resp = self.client.get(f"/api/v1/runs/{run_id}")
        self.assertEqual(lookup_resp.status_code, 200)
        data = lookup_resp.json()
        self.assertEqual(data["run_id"], run_id)
        self.assertEqual(data["status"], "COMPLETED")


if __name__ == "__main__":
    unittest.main()
