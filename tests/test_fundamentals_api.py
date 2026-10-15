"""Fundamental page endpoints: statements with growth, peers, covered list."""

import unittest

from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api.routes.fundamentals import _growth, _cagr


class TestHelpers(unittest.TestCase):
    def test_growth_and_cagr(self):
        self.assertEqual(_growth(110.0, 100.0), 10.0)
        self.assertIsNone(_growth(10.0, -5.0))  # growth from a loss is not a percentage
        self.assertIsNone(_growth(None, 5.0))
        self.assertEqual(_cagr([100.0, 110.0, 121.0], 2), 10.0)
        self.assertIsNone(_cagr([100.0], 3))


class TestEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_annual_statements(self):
        r = self.client.get("/api/v1/fundamentals/TCS/statements")
        self.assertEqual(r.status_code, 200)
        j = r.json()
        keys = [l["key"] for l in j["pnl"]["lines"]]
        for k in ("revenue", "op_profit", "net_profit", "eps"):
            self.assertIn(k, keys)
        sales = next(l for l in j["pnl"]["lines"] if l["key"] == "revenue")
        self.assertEqual(len(sales["values"]), len(j["pnl"]["periods"]))
        self.assertIsNone(sales["growth"][0])  # nothing to compare the first year with
        self.assertIn("balance_sheet", j)
        self.assertIn("compounded", j)

    def test_quarterly_and_unknown(self):
        j = self.client.get("/api/v1/fundamentals/TCS/statements?period=quarterly").json()
        self.assertEqual(j["period"], "quarterly")
        self.assertNotIn("balance_sheet", j)
        self.assertEqual(self.client.get("/api/v1/fundamentals/NOPE123/statements").status_code, 404)

    def test_peers_and_covered(self):
        p = self.client.get("/api/v1/fundamentals/TCS/peers").json()
        self.assertTrue(any(x["is_self"] for x in p["peers"]))
        self.assertIn("pe", p["median"])
        c = self.client.get("/api/v1/fundamentals/covered?limit=5").json()
        self.assertLessEqual(len(c["largest"]), 5)
