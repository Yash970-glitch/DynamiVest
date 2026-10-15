"""Technical page endpoints: scanner and per-stock view."""

import unittest

from fastapi.testclient import TestClient

from backend.api.main import app


class TestTechnicals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.scan = cls.client.get("/api/v1/technicals/scan").json()

    def test_scan_is_ranked_and_honest(self):
        rows = self.scan["rows"]
        self.assertGreater(len(rows), 100)
        scores = [r["score"] for r in rows]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(0 <= scores[-1] <= scores[0] <= 100)
        self.assertEqual(len(self.scan["score_deciles"]), 10)
        self.assertIn("p_up", self.scan["base_rate"])

    def test_setup_filter(self):
        r = self.client.get("/api/v1/technicals/scan?setup=strong_uptrend").json()
        self.assertTrue(all("strong_uptrend" in x["setups"] for x in r["rows"]))
        self.assertEqual(self.client.get("/api/v1/technicals/scan?setup=nope").status_code, 400)

    def test_stock_view(self):
        r = self.client.get("/api/v1/technicals/TCS")
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertGreater(len(j["candles"]), 200)
        self.assertIn("market_structure", j["agent"]["output"])
        self.assertIn("rank", j["setup_history"])
        proj = j["projection"]
        self.assertEqual(len(proj["median"]), 21)  # day 0 plus 20 trading days
        self.assertEqual(proj["median"][0], 0.0)
        # same episodes the agent found, in the same order
        agent_dates = [m["historical_date"] for m in j["agent"]["output"]["pattern_relationship"]["top_historical_matches"]]
        self.assertEqual([e["date"] for e in proj["episodes"][:len(agent_dates)]], agent_dates)
        self.assertEqual(self.client.get("/api/v1/technicals/NOPE123").status_code, 404)
