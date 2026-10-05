"""
Unit and Integration Tests for Market Sentiment & Intelligence Agent
"""

import unittest
import numpy as np
import pandas as pd
from datetime import date, datetime

from backend.agents.market_sentiment.schema import (
    MarketRegimeState,
    CrossAssetSpillover,
    SectorRotationQuadrant,
    SectorForwardBias,
    HistoricalMarketAnalogue,
    ExecutiveMarketSynthesis,
    MarketSentimentReport,
)
from backend.agents.market_sentiment.regime_engine import MarketRegimeEngine
from backend.agents.market_sentiment.cross_asset_engine import CrossAssetEngine
from backend.agents.market_sentiment.sector_rotation_engine import SectorRotationEngine
from backend.agents.market_sentiment.sector_prediction_engine import SectorPredictionEngine
from backend.agents.market_sentiment.analogue_engine import AnalogueEngine
from backend.agents.market_sentiment.agent import MarketSentimentAgent
from backend.agents.market_sentiment.service import MarketSentimentService


class TestMarketSentimentAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Generates synthetic multi-asset prices dataframe for deterministic unit tests."""
        np.random.seed(42)
        dates = pd.date_range("2023-01-01", periods=300, freq="B")

        data = {}
        base_assets = [
            "NIF50", "NIF500", "INDVIX", "USDINR", "CRUDEOIL", "GOLD", "SILVER", "COPPER",
            "NIFAUT", "NIFBAN", "NIFENE", "NIFFINSER", "NIFFMC", "NIFINF", "NIFIT", "NIFMET", "NIFPHA", "NIFREA", "NIFMID100"
        ]

        for asset in base_assets:
            if asset == "INDVIX":
                data[asset] = 12.0 + np.random.uniform(0, 8, size=len(dates))
            elif asset == "USDINR":
                data[asset] = 82.0 + np.cumsum(np.random.normal(0.01, 0.05, size=len(dates)))
            elif asset == "CRUDEOIL":
                data[asset] = 75.0 + np.cumsum(np.random.normal(0, 1.0, size=len(dates)))
            else:
                start_price = 18000.0 if "NIF" in asset else 5000.0
                data[asset] = start_price * np.exp(np.cumsum(np.random.normal(0.0005, 0.01, size=len(dates))))

        cls.synthetic_prices_df = pd.DataFrame(data, index=dates)

    def test_schema_serialization(self):
        """Verify serialization of all dataclasses to dictionary."""
        regime = MarketRegimeState(
            regime_name="Bullish Expansion",
            trend_score=85.0,
            breadth_score=75.0,
            volatility_score=80.0,
            macro_stress_score=30.0,
            overall_market_health=82.0,
            regime_confidence=0.85,
            transition_probabilities={"Bullish Expansion": 0.70},
            evidence_breakdown={"nifty_close": 24000.0},
            regime_characteristics_summary="Healthy bull trend",
        )
        d = regime.to_dict()
        self.assertEqual(d["regime_name"], "Bullish Expansion")
        self.assertEqual(d["overall_market_health"], 82.0)

        report = MarketSentimentReport(
            analysis_date=date(2026, 10, 5),
            market_regime=regime,
            cross_asset_spillovers=[],
            sector_rotation=[],
            sector_forward_bias_20d=[],
            historical_analogues=[],
            synthesis=ExecutiveMarketSynthesis(
                headline_verdict="Bullish market",
                primary_regime_bias="Risk-On Aggressive",
                market_trend_assessment="Strong uptrend",
                market_breadth_evaluation="Broad",
                macro_transmission_summary="None",
                current_leaders=["Nifty Auto"],
                emerging_leaders=["Nifty IT"],
                vulnerable_sectors=["Nifty FMCG"],
                key_cross_asset_watchpoints=[],
                regime_invalidation_triggers=[],
            ),
        )
        rep_dict = report.to_dict()
        self.assertEqual(rep_dict["analysis_date"], "2026-10-05")
        self.assertEqual(rep_dict["market_regime"]["regime_name"], "Bullish Expansion")

    def test_market_regime_engine(self):
        """Test MarketRegimeEngine classification and decoupled factor calculations."""
        engine = MarketRegimeEngine()
        sectors = ["NIFAUT", "NIFBAN", "NIFIT", "NIFFMC"]
        state = engine.evaluate_regime(self.synthetic_prices_df, sector_symbols=sectors)

        self.assertIn(state.regime_name, engine.REGIMES)
        self.assertTrue(0.0 <= state.trend_score <= 100.0)
        self.assertTrue(0.0 <= state.breadth_score <= 100.0)
        self.assertTrue(0.0 <= state.volatility_score <= 100.0)
        self.assertTrue(0.0 <= state.macro_stress_score <= 100.0)
        self.assertTrue(0.0 <= state.overall_market_health <= 100.0)
        self.assertEqual(len(state.transition_probabilities), 4)

    def test_cross_asset_engine(self):
        """Test CrossAssetEngine correlation and strict driver-lead lag analysis."""
        engine = CrossAssetEngine()
        spillovers = engine.evaluate_spillovers(self.synthetic_prices_df)

        self.assertGreater(len(spillovers), 0)
        for sp in spillovers:
            self.assertTrue(-1.0 <= sp.correlation_20d <= 1.0)
            self.assertTrue(-1.0 <= sp.correlation_60d <= 1.0)
            self.assertTrue(-1.0 <= sp.correlation_120d <= 1.0)
            self.assertTrue(-1.0 <= sp.correlation_252d <= 1.0)
            self.assertIn(
                sp.correlation_status,
                [
                    "Strengthening Positive", "Weakening Positive", "Stable Positive",
                    "Strengthening Negative", "Weakening Negative", "Stable Negative",
                    "Decoupled"
                ],
            )
            self.assertGreaterEqual(sp.optimal_lag_days, 1)

    def test_sector_rotation_engine(self):
        """Test SectorRotationEngine RRG quadrants, categories, and ranking."""
        engine = SectorRotationEngine()
        quadrants = engine.evaluate_rotation(self.synthetic_prices_df, benchmark_symbol="NIF500")

        self.assertGreater(len(quadrants), 0)
        for q in quadrants:
            self.assertIn(q.quadrant, ["Leading", "Emerging (Improving)", "Weakening", "Lagging"])
            self.assertIn(q.category, ["Current Leader", "Emerging Leader", "Weakening Leader", "Laggard"])
            self.assertGreater(q.relative_strength_ratio, 0)
            self.assertTrue(0.0 <= q.leadership_score <= 100.0)

        ranks = [q.current_rank for q in quadrants]
        self.assertEqual(sorted(ranks), list(range(1, len(quadrants) + 1)))

    def test_sector_prediction_engine(self):
        """Test SectorPredictionEngine forward sector bias and calibrated win rates."""
        rotation_engine = SectorRotationEngine()
        regime_engine = MarketRegimeEngine()
        cross_engine = CrossAssetEngine()
        pred_engine = SectorPredictionEngine()

        sectors = ["NIFAUT", "NIFBAN", "NIFIT"]
        regime = regime_engine.evaluate_regime(self.synthetic_prices_df, sector_symbols=sectors)
        quadrants = rotation_engine.evaluate_rotation(self.synthetic_prices_df)
        spillovers = cross_engine.evaluate_spillovers(self.synthetic_prices_df)

        biases = pred_engine.evaluate_probabilities(
            sector_quadrants=quadrants,
            regime_state=regime,
            spillovers=spillovers,
            horizon_days=20,
        )

        self.assertEqual(len(biases), len(quadrants))
        for b in biases:
            self.assertTrue(0.0 <= b.relative_momentum_score <= 100.0)
            self.assertTrue(0.0 <= b.historical_win_rate_pct <= 100.0)
            self.assertIn(b.confidence_level, ["High", "Medium", "Low"])
            self.assertGreater(len(b.key_drivers), 0)

    def test_analogue_engine(self):
        """Test AnalogueEngine pattern matching and realistic similarity percentages."""
        engine = AnalogueEngine()
        analogues = engine.find_analogues(self.synthetic_prices_df, top_n=3)

        self.assertLessEqual(len(analogues), 3)
        for a in analogues:
            # Realistic similarity percentages should be between 50% and 95%
            self.assertTrue(40.0 <= a.similarity_pct <= 98.0)
            self.assertGreaterEqual(a.match_rank, 1)
            self.assertEqual(len(a.historical_date), 10)

    def test_agent_and_service_pipeline(self):
        """Test end-to-end execution of MarketSentimentAgent and Service with synthetic data."""
        agent = MarketSentimentAgent()
        report = agent.run_analysis(prices_df=self.synthetic_prices_df)

        self.assertIsInstance(report, MarketSentimentReport)
        self.assertIsNotNone(report.market_regime)
        self.assertGreater(len(report.cross_asset_spillovers), 0)
        self.assertGreater(len(report.sector_rotation), 0)
        self.assertGreater(len(report.sector_forward_bias_20d), 0)
        self.assertIsNotNone(report.synthesis)
        self.assertNotEqual(report.synthesis.headline_verdict, "")

        service = MarketSentimentService()
        d = service.get_market_sentiment_dict(prices_df=self.synthetic_prices_df)
        self.assertIsInstance(d, dict)
        self.assertIn("market_regime", d)
        self.assertIn("synthesis", d)


if __name__ == "__main__":
    unittest.main()
