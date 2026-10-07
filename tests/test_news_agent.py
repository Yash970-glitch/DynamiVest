"""
Unit Tests for Financial News Intelligence & Catalyst Agent
"""

import unittest
from unittest.mock import MagicMock, patch
from datetime import datetime, date, timezone

from backend.agents.news.schema import (
    EntityImpact,
    HistoricalReaction,
    NewsArticle,
    NewsEvent,
    CompanyNewsState,
    MacroNewsImpactState,
    MarketNewsState,
    NewsIntelligenceReport,
)
from backend.agents.news.entity_resolver import EntityResolver
from backend.agents.news.catalyst_engine import CatalystEngine
from backend.agents.news.event_study import EventStudyEngine
from backend.agents.news.agent import NewsIntelligenceAgent, _score_to_direction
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
        primary_imp = EntityImpact(
            entity_name="TCS",
            entity_type="company",
            direction="POSITIVE",
            magnitude=80,
            confidence=0.90,
            time_horizon="1-4W",
            reason="Large multi-year digital transformation deal expands revenue visibility.",
        )
        reaction = HistoricalReaction(
            status="AVAILABLE",
            return_1d=0.0185,
            return_3d=0.0240,
            return_5d=0.0342,
            return_20d=0.0510,
        )
        ev = NewsEvent(
            headline="TCS bags $1B digital transformation deal",
            event_category="Corporate",
            catalyst_type="order_win",
            article_sentiment_score=0.72,
            importance_score=75,
            primary_impact=primary_imp,
            entity_impacts=[primary_imp],
            historical_reaction=reaction,
            symbol="TCS",
            company_id=5,
        )
        d = ev.to_dict()
        self.assertEqual(d["catalyst_type"], "order_win")
        self.assertEqual(d["importance_score"], 75)
        self.assertEqual(d["primary_impact"]["direction"], "POSITIVE")
        self.assertEqual(d["historical_reaction"]["status"], "AVAILABLE")
        self.assertEqual(d["historical_reaction"]["return_1d"], 0.0185)

    def test_news_intelligence_report_serialization(self):
        m_state = MacroNewsImpactState(
            positive_catalysts_count=4,
            negative_catalysts_count=2,
            neutral_catalysts_count=1,
            high_impact_positive_count=2,
            high_impact_negative_count=1,
            net_news_impact=22.5,
            dominant_direction="POSITIVE",
            confidence=0.85,
            dominant_positive_catalysts=["IT Services Export Tailwinds (+78)"],
            dominant_negative_catalysts=["Crude Oil Shock (-82)"],
            sector_impact_map={
                "Automobiles": {
                    "direction": "NEGATIVE",
                    "magnitude": 82,
                    "confidence": 0.89,
                    "time_horizon": "1-4W",
                    "reason": "Input cost margin pressure.",
                }
            },
            impact_summary_narrative="Net news impact positive for exporters.",
        )
        c_state = CompanyNewsState(
            symbol="INFY",
            company_id=2,
            company_name="Infosys Ltd",
            article_count=1,
            average_article_sentiment=0.35,
            net_financial_impact_score=45.0,
            dominant_direction="VERY_POSITIVE",
            confidence=0.88,
            top_headlines=["Infosys wins large European deal"],
            impact_reasons=["Deal expansion supports growth"],
            catalyst_summary="Strong positive news flow.",
        )
        report = NewsIntelligenceReport(
            as_of_date=date(2026, 10, 6),
            market_news_state=m_state,
            company_states={"INFY": c_state},
            quota_status={"calls_used": 5, "remaining_calls": 95},
            executive_summary="Executive synthesis test.",
        )
        d = report.to_dict()
        self.assertEqual(d["as_of_date"], "2026-10-06")
        self.assertIn("INFY", d["company_states"])
        self.assertEqual(d["market_news_state"]["dominant_direction"], "POSITIVE")
        self.assertEqual(d["market_news_state"]["net_news_impact"], 22.5)


    def test_historical_reaction_unavailable(self):
        reaction = HistoricalReaction(status="UNAVAILABLE")
        d = reaction.to_dict()
        self.assertEqual(d["status"], "UNAVAILABLE")
        self.assertIsNone(d["return_1d"])


class TestEntityResolver(unittest.TestCase):
    """Test entity normalization and ticker resolution."""

    def setUp(self):
        self.resolver = EntityResolver()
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


class TestCatalystEngineFinancialImpact(unittest.TestCase):
    """Test separation of linguistic sentiment from financial impact & multi-entity impacts."""

    def setUp(self):
        self.engine = CatalystEngine()
        self.comp_reliance = {"company_id": 8, "symbol": "RELIANCE", "company_name": "Reliance Industries Ltd", "sector_id": 59, "sector_name": "Refineries"}

    def test_corporate_earnings_beat_financial_impact(self):
        art = {
            "title": "Reliance Q2 net profit jumps 15% beating street estimates",
            "snippet": "Strong operational performance across retail and telecom segments.",
            "source": "economictimes.indiatimes.com",
            "entities": [{"symbol": "RELIANCE.NS", "sentiment_score": 0.65}],
        }
        ev = self.engine.classify_article(art, resolved_company=self.comp_reliance)
        self.assertEqual(ev.catalyst_type, "earnings_beat")
        self.assertIn("POSITIVE", ev.primary_impact.direction)
        self.assertGreaterEqual(ev.primary_impact.magnitude, 80)
        self.assertGreaterEqual(ev.primary_impact.confidence, 0.85)
        self.assertIn("operating quarterly earnings", ev.primary_impact.reason.lower())

    def test_corporate_regulatory_action_financial_impact(self):
        art = {
            "title": "SEBI issues show cause notice over disclosure irregularities",
            "snippet": "Regulator probes transaction governance violations.",
            "source": "livemint.com",
            "entities": [{"symbol": "RELIANCE.NS", "sentiment_score": -0.55}],
        }
        ev = self.engine.classify_article(art, resolved_company=self.comp_reliance)
        self.assertEqual(ev.catalyst_type, "regulatory_action")
        self.assertEqual(ev.primary_impact.direction, "VERY_NEGATIVE")
        self.assertGreaterEqual(ev.primary_impact.magnitude, 80)
        self.assertIn("compliance overhang", ev.primary_impact.reason.lower())

    def test_asymmetric_multi_entity_impact_crude_shock(self):
        """
        Verify that a single crude oil shock generates ASYMMETRIC impacts:
        Negative for Automobiles and Paints, but Positive for Oil Explorers!
        """
        art = {
            "title": "Crude oil rallies sharply past $85 as OPEC tightens export quotas",
            "snippet": "Middle East supply disruptions elevate Brent futures.",
            "source": "business-standard.com",
            "entities": [],
        }
        ev = self.engine.classify_article(art, resolved_company=None)
        self.assertEqual(ev.catalyst_type, "crude_shock")

        impact_by_name = {ei.entity_name: ei for ei in ev.entity_impacts}

        # Automobiles should be NEGATIVE
        self.assertIn("Automobiles Sector", impact_by_name)
        self.assertEqual(impact_by_name["Automobiles Sector"].direction, "NEGATIVE")
        self.assertGreaterEqual(impact_by_name["Automobiles Sector"].magnitude, 80)

        # Paints should be VERY_NEGATIVE
        self.assertIn("Paints & Coatings", impact_by_name)
        self.assertEqual(impact_by_name["Paints & Coatings"].direction, "VERY_NEGATIVE")

        # Oil Explorers should be POSITIVE
        self.assertIn("Oil & Gas Explorers", impact_by_name)
        self.assertEqual(impact_by_name["Oil & Gas Explorers"].direction, "POSITIVE")

    def test_asymmetric_multi_entity_impact_currency_depreciation(self):
        """
        Verify Rupee slides: Positive for IT and Pharma exporters, Negative for Importers.
        """
        art = {
            "title": "Rupee falls to record low against US dollar amid capital outflows",
            "snippet": "USD/INR crosses 84 mark as foreign investors pare holdings.",
            "source": "economictimes.indiatimes.com",
            "entities": [],
        }
        ev = self.engine.classify_article(art, resolved_company=None)
        self.assertEqual(ev.catalyst_type, "currency_volatility")

        impact_by_name = {ei.entity_name: ei for ei in ev.entity_impacts}
        self.assertIn("IT Services Sector", impact_by_name)
        self.assertEqual(impact_by_name["IT Services Sector"].direction, "POSITIVE")
        self.assertIn("Capital Goods & Importers", impact_by_name)
        self.assertEqual(impact_by_name["Capital Goods & Importers"].direction, "NEGATIVE")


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

        agent = NewsIntelligenceAgent(client=mock_client)
        with patch.object(agent, "check_stock_move_trigger", return_value=(True, "Significant 1D move: +3.20%", 0.032, 0.045)):
            report = agent.run_analysis(symbols=["TCS"])

        self.assertIsInstance(report, NewsIntelligenceReport)
        self.assertIn("TCS", report.company_states)
        self.assertEqual(report.company_states["TCS"].article_count, 1)
        self.assertIn("POSITIVE", report.company_states["TCS"].dominant_direction)
        self.assertGreaterEqual(report.company_states["TCS"].net_financial_impact_score, 50.0)
        self.assertEqual(report.quota_status["remaining_calls"], 96)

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

        with patch.object(agent, "check_stock_move_trigger", return_value=(False, "Move within normal band: +0.4%", 0.004, 0.01)):
            comp_state = agent.get_company_news_state("INFY", force_fetch=False)

        self.assertTrue(comp_state.fetch_suppressed)
        self.assertEqual(comp_state.article_count, 0)
        self.assertEqual(comp_state.dominant_direction, "NEUTRAL")
        mock_client.get_company_news.assert_not_called()


if __name__ == "__main__":
    unittest.main()
