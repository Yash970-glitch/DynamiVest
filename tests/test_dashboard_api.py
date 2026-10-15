"""Dashboard endpoints read real rows from Postgres; these check shape and honesty rules."""

import unittest

from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api.routes.dashboard import _base_close, _quote


class TestDashboardHelpers(unittest.TestCase):
    def test_gap_hides_daily_change_and_short_returns(self):
        from datetime import date, timedelta
        dates = [date(2026, 1, 1) + timedelta(days=i) for i in range(200)] + [date(2026, 10, 5)]
        closes = [100.0 + i for i in range(200)] + [500.0]
        q = _quote("NIFMET", {"db_name": "Nifty Metal", "dates": dates, "closes": closes})
        self.assertIsNotNone(q["gap"])
        self.assertIsNone(q["change_pct"])
        self.assertIsNone(q["returns"]["1W"])
        self.assertIsNone(q["returns"]["1M"])

    def test_base_close_requires_nearby_candle(self):
        from datetime import date
        dates = [date(2026, 7, 17), date(2026, 10, 5)]
        self.assertIsNone(_base_close(dates, [1.0, 2.0], date(2026, 9, 28), 7))
        self.assertEqual(_base_close(dates, [1.0, 2.0], date(2026, 7, 18), 91), 1.0)


class TestDashboardEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_indices(self):
        r = self.client.get("/api/v1/dashboard/indices")
        self.assertEqual(r.status_code, 200)
        nifty = next(q for q in r.json() if q["symbol"] == "NIF50")
        self.assertTrue(nifty["available"])
        self.assertIn("1W", nifty["returns"])

    def test_candles_and_unknown_index(self):
        r = self.client.get("/api/v1/dashboard/indices/NIF50/candles")
        self.assertEqual(r.status_code, 200)
        self.assertGreater(len(r.json()["candles"]), 100)
        self.assertEqual(self.client.get("/api/v1/dashboard/indices/NOPE/candles").status_code, 404)

    def test_market_overview_and_news(self):
        ov = self.client.get("/api/v1/dashboard/market-overview").json()
        for k in ("regime", "index_breadth", "stock_breadth", "sector_heatmap", "news_sentiment"):
            self.assertIn(k, ov)
        news = self.client.get("/api/v1/dashboard/news?kind=filings&limit=5").json()
        self.assertTrue(all(i["source"] == "nse_announcement" for i in news["items"]))

    def test_agents_and_freshness(self):
        self.assertEqual(self.client.get("/api/v1/dashboard/agents").status_code, 200)
        f = self.client.get("/api/v1/dashboard/freshness").json()
        self.assertIn("index_prices", f)
