"""
Unit Tests for News Intelligence & Catalyst Agent
"""

import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, date, timezone

from backend.agents.news.schema import (
    NewsArticle,
    NewsEvent,
    CompanyNewsState,
    MarketNewsState,
    NewsIntelligenceReport,
)
from backend.agents.news.entity_resolver import EntityResolver
from backend.agents.news.catalyst_engine import CatalystEngine
from backend.agents.news.event_study import EventStudyEngine
from backend.agents.news.agent import NewsIntelligenceAgent, _sentiment_to_label
from backend.agents.news.service import NewsIntelligenceService


class TestNewsSchema(unittest.TestCase):
    """Test schema data structures and JSON serialization."""

    def test_news_article_serialization(self):
        art = NewsArticle(
            uuid="test-uuid-1",
            title="Reliance announces major green hydrogen investment",
            description="Reliance Industries commits 50,000 cr to green energy",
            snippet="Major capex announced",
            url="https://economictimes.indiatimes.com/article1",
            source_name="economictimes.indiatimes.com",
            published_at=datetime(2026, 10, 6, 10, 0, tzinfo=timezone.utc),
            symbols=["RELIANCE.NS"],
            sentiment_score=0.65,
        )
        d = art.to_dict()
        self.assertEqual(d["uuid"], "test-uuid-1")
        self.assertEqual(d["sentiment_score"], 0.65)
        self.assertIn("2026-10-06T10:00:00", d["published_at"])

    def test_news_event_serialization(self):
        ev = NewsEvent(
            headline="TCS bags $1B digital transformation deal",
            event_category="Corporate",
            catalyst_type="order_win",
            entity_sentiment_score=0.72,
            importance_score=75,
            expected_impact="Positive",
            expected_horizon="1-4W",
            symbol="TCS",
            company_id=5,
            observed_return_1d=0.0185,
            observed_return_5d=0.0342,
        )
        d = ev.to_dict()
        self.assertEqual(d["catalyst_type"], "order_win")
        self.assertEqual(d["importance_score"], 75)
        self.assertEqual(d["observed_return_1d"], 0.0185)

    def test_news_intelligence_report_serialization(self):
        m_state = MarketNewsState(
            macro_theme="Crude Oil supply dynamics",
            overall_market_sentiment=0.15,
            sentiment_label="Mildly Bullish",
            market_headlines=["Market opens higher amidst positive global cues"],
            synthesis_summary="Market stable.",
        )
        c_state = CompanyNewsState(
            symbol="INFY",
            company_id=2,
            company_name="Infosys Ltd",
            article_count=1,
            average_sentiment=0.35,
            sentiment_label="Strongly Bullish",
            sentiment_dispersion=0.0,
            catalyst_summary="Strong positive news flow.",
        )
        report = NewsIntelligenceReport(
            as_of_date=date(2026, 10, 6),
            company_states={"INFY": c_state},
            market_news_state=m_state,
            quota_status={"calls_used": 5, "remaining_calls": 95},
            executive_summary="Executive synthesis test.",
        )
        d = report.to_dict()
        self.assertEqual(d["as_of_date"], "2026-10-06")
        self.assertIn("INFY", d["company_states"])
        self.assertEqual(d["market_news_state"]["sentiment_label"], "Mildly Bullish")


class TestEntityResolver(unittest.TestCase):
    """Test entity normalization and ticker resolution."""

    def setUp(self):
        self.resolver = EntityResolver()
        # Seed cache manually for isolated unit test
        self.resolver._initialized = True
        self.resolver._symbol_cache = {
            "RELIANCE": {"company_id": 8, "symbol": "RELIANCE", "company_name": "Reliance Industries Ltd", "sector_id": 59},
            "RELIANCE.NS": {"company_id": 8, "symbol": "RELIANCE", "company_name": "Reliance Industries Ltd", "sector_id": 59},
            "TCS": {"company_id": 5, "symbol": "TCS", "company_name": "Tata Consultancy Services Ltd", "sector_id": 2},
            "TCS.NS": {"company_id": 5, "symbol": "TCS", "company_name": "Tata Consultancy Services Ltd", "sector_id": 2},
        }
        self.resolver._name_cache = {
            "reliance": {"company_id": 8, "symbol": "RELIANCE", "company_name": "Reliance Industries Ltd", "sector_id": 59},
            "tata consultancy services": {"company_id": 5, "symbol": "TCS", "company_name": "Tata Consultancy Services Ltd", "sector_id": 2},
        }

    def test_symbol_resolution(self):
        res = self.resolver.resolve_symbol("RELIANCE.NS")
        self.assertIsNotNone(res)
        self.assertEqual(res["symbol"], "RELIANCE")

        # Strip .BO
        res_bo = self.resolver.resolve_symbol("TCS.BO")
        self.assertIsNotNone(res_bo)
        self.assertEqual(res_bo["symbol"], "TCS")

    def test_entity_list_resolution(self):
        entities = [
            {"symbol": "RELIANCE.NS", "sentiment_score": 0.42, "match_score": 0.95},
            {"symbol": "UNKNOWN.XX", "sentiment_score": 0.0},
        ]
        resolved = self.resolver.resolve_entities(entities)
        self.assertEqual(len(resolved), 1)
        self.assertEqual(resolved[0]["symbol"], "RELIANCE")
        self.assertEqual(resolved[0]["sentiment_score"], 0.42)


class TestCatalystEngine(unittest.TestCase):
    """Test catalyst classification and importance scoring."""

    def setUp(self):
        self.engine = CatalystEngine()
        self.comp_reliance = {"company_id": 8, "symbol": "RELIANCE", "company_name": "Reliance Industries Ltd", "sector_id": 59}

    def test_classify_corporate_earnings_beat(self):
        art = {
            "title": "Reliance Q2 net profit jumps 15% beating street estimates",
            "snippet": "Strong performance across retail and telecom segments drove quarterly earnings.",
            "source": "economictimes.indiatimes.com",
            "entities": [{"symbol": "RELIANCE.NS", "sentiment_score": 0.65}],
        }
        ev = self.engine.classify_article(art, resolved_company=self.comp_reliance)
        self.assertEqual(ev.catalyst_type, "earnings_beat")
        self.assertEqual(ev.event_category, "Corporate")
        self.assertEqual(ev.expected_impact, "Positive")
        self.assertGreaterEqual(ev.importance_score, 80)

    def test_classify_corporate_regulatory_action(self):
        art = {
            "title": "SEBI issues show cause notice over compliance disclosure",
            "snippet": "Regulator probes past transaction irregularities.",
            "source": "livemint.com",
            "entities": [{"symbol": "RELIANCE.NS", "sentiment_score": -0.55}],
        }
        ev = self.engine.classify_article(art, resolved_company=self.comp_reliance)
        self.assertEqual(ev.catalyst_type, "regulatory_action")
        self.assertEqual(ev.expected_impact, "Negative")
        self.assertGreaterEqual(ev.importance_score, 85)

    def test_classify_macro_crude_shock(self):
        art = {
            "title": "Crude oil surges past $85 as OPEC tightens export quotas",
            "snippet": "Supply disruptions in Middle East push Brent futures sharply higher.",
            "source": "business-standard.com",
            "entities": [],
        }
        ev = self.engine.classify_article(art, resolved_company=None)
        self.assertEqual(ev.catalyst_type, "crude_shock")
        self.assertEqual(ev.event_category, "Macro")

    def test_classify_macro_rbi_rate(self):
        art = {
            "title": "RBI MPC keeps repo rate unchanged at 6.5%, maintains withdrawal of accommodation",
            "snippet": "Governor highlights inflation trajectory and domestic economic resilience.",
            "source": "economictimes.indiatimes.com",
            "entities": [],
        }
        ev = self.engine.classify_article(art, resolved_company=None)
        self.assertEqual(ev.catalyst_type, "interest_rate_decision")
        self.assertEqual(ev.event_category, "Macro")


class TestSentimentHelpers(unittest.TestCase):
    """Test sentiment to label mapping."""

    def test_sentiment_labels(self):
        self.assertEqual(_sentiment_to_label(0.45), "Strongly Bullish")
        self.assertEqual(_sentiment_to_label(0.15), "Mildly Bullish")
        self.assertEqual(_sentiment_to_label(0.02), "Neutral")
        self.assertEqual(_sentiment_to_label(-0.15), "Mildly Bearish")
        self.assertEqual(_sentiment_to_label(-0.45), "Strongly Bearish")


class TestNewsAgentWorkflow(unittest.TestCase):
    """Test high-level news agent workflow with mocked client."""

    @patch("backend.agents.news.catalyst_engine.CatalystEngine.persist_event", return_value=1)
    def test_run_analysis_with_mocked_client(self, mock_persist):
        mock_client = MagicMock()
        mock_client.get_quota_status.return_value = {
            "provider_name": "Marketaux",
            "usage_date": "2026-10-06",
            "calls_used": 4,
            "max_daily_calls": 100,
            "remaining_calls": 96,
            "can_request": True,
        }

        mock_client.get_company_news.return_value = [
            {
                "uuid": "art-1",
                "title": "TCS bags mega $500M contract with European bank",
                "snippet": "Tata Consultancy Services announced key multi-year deal.",
                "source": "economictimes.indiatimes.com",
                "published_at": "2026-10-06T06:00:00Z",
                "entities": [{"symbol": "TCS.NS", "sentiment_score": 0.55}],
            }
        ]

        mock_client.get_market_news.return_value = [
            {
                "uuid": "mkt-1",
                "title": "NIFTY tests fresh record highs led by IT and Banks",
                "snippet": "Broad market rallies on institutional inflows.",
                "source": "business-standard.com",
                "published_at": "2026-10-06T07:00:00Z",
                "entities": [{"sentiment_score": 0.40}],
            }
        ]

        mock_client.get_topic_news.return_value = []

        # Create Agent with mocked client and event study engine
        agent = NewsIntelligenceAgent(client=mock_client)
        # Mock check_stock_move_trigger to return True for TCS
        with patch.object(agent, "check_stock_move_trigger", return_value=(True, "Significant 1D move: +3.20%", 0.032, 0.045)):
            report = agent.run_analysis(symbols=["TCS"])

        self.assertIsInstance(report, NewsIntelligenceReport)
        self.assertIn("TCS", report.company_states)
        self.assertEqual(report.company_states["TCS"].article_count, 1)
        self.assertEqual(report.company_states["TCS"].sentiment_label, "Strongly Bullish")
        self.assertFalse(report.company_states["TCS"].fetch_suppressed)
        self.assertEqual(report.quota_status["remaining_calls"], 96)
        # Ensure synthesis text does NOT contain trading buy/sell orders
        self.assertNotIn("BUY", report.executive_summary)
        self.assertNotIn("SELL", report.executive_summary)

        # Service wrapper test
        service = NewsIntelligenceService(agent=agent)
        with patch.object(agent, "check_stock_move_trigger", return_value=(True, "Significant 1D move", 0.032, None)):
            report_dict = service.get_news_intelligence_dict(symbols=["TCS"])
        self.assertIn("company_states", report_dict)
        self.assertIn("market_news_state", report_dict)

    @patch("backend.agents.news.catalyst_engine.CatalystEngine.persist_event", return_value=1)
    def test_stock_move_trigger_suppression(self, mock_persist):
        """Verify that routine calm stocks do not waste API quota."""
        mock_client = MagicMock()
        agent = NewsIntelligenceAgent(client=mock_client)

        # Mock move check returning not triggered (|ΔP| < 2.5%)
        with patch.object(agent, "check_stock_move_trigger", return_value=(False, "Move within normal band: +0.4%", 0.004, 0.01)):
            comp_state = agent.get_company_news_state("INFY", force_fetch=False)

        # Verified: query was suppressed, client.get_company_news was NEVER called!
        self.assertTrue(comp_state.fetch_suppressed)
        self.assertEqual(comp_state.article_count, 0)
        self.assertEqual(comp_state.sentiment_label, "Neutral")
        mock_client.get_company_news.assert_not_called()

    def test_rich_transmission_and_severity(self):
        """Verify rich economic transmission and severity level assignment."""
        engine = CatalystEngine()
        art = {
            "title": "Crude oil rallies 4% as Middle East tensions escalate",
            "snippet": "Supply concerns surge as shipping routes face heightened disruption risks.",
            "source": "economictimes.indiatimes.com",
            "entities": [],
        }
        ev = engine.classify_article(art, resolved_company=None)
        self.assertEqual(ev.catalyst_type, "crude_shock")
        self.assertEqual(ev.severity_level, "Critical / Systemic Shock")
        self.assertIn("trade deficit", ev.transmission_mechanism)
        self.assertIn("Automobiles", ev.impacted_sectors)
        self.assertIn("Paints & Varnishes", ev.impacted_sectors)
        self.assertIn("Crude Oil Futures", ev.impacted_asset_classes)


if __name__ == "__main__":
    unittest.main()
