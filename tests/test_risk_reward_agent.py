"""
Unit and Integration Tests for Risk & Reward Agent
"""

import unittest
from datetime import date, datetime
import pandas as pd
import numpy as np

from backend.database.connection import get_connection
from backend.agents.risk_reward.schema import (
    RiskRewardReport,
    HistoricalRiskMetrics,
    RiskProfileBreakdown,
    RequiredReturnHurdle,
    MultiHorizonExpectedReturn,
    AlphaAssessment,
    RiskAdjustedMetrics,
    ReturnScenarios,
    SignalAlignmentSummary,
    OpportunityAlternative,
    RiskFreeRateReference,
)
from backend.agents.risk_reward.risk_engine import RiskEngine
from backend.agents.risk_reward.return_engine import ReturnEngine
from backend.agents.risk_reward.synthesis_engine import SynthesisEngine
from backend.agents.risk_reward.agent import RiskRewardAgent
from backend.agents.common.evidence_store import AgentEvidenceStore


class TestRiskEngine(unittest.TestCase):
    """Test suite for deterministic quantitative risk calculations."""

    def setUp(self):
        self.engine = RiskEngine()
        # Generate 100 days of synthetic price data with known trend & volatility
        dates = pd.date_range("2026-01-01", periods=100, freq="B")
        np.random.seed(42)
        returns = np.random.normal(0.0005, 0.015, 100)
        prices = 1000.0 * np.cumprod(1.0 + returns)
        self.df_prices = pd.DataFrame({
            "candle_datetime": dates,
            "open_price": prices * 0.99,
            "high_price": prices * 1.01,
            "low_price": prices * 0.98,
            "close_price": prices,
            "volume": np.random.randint(100_000, 500_000, 100),
        })

    def test_compute_historical_risk_metrics(self):
        """Verify volatility, downside deviation, VaR, CVaR, and max drawdown calculations."""
        metrics = self.engine.compute_historical_risk(
            df_prices=self.df_prices,
            risk_free_rate_pct=7.14,
        )
        self.assertIsInstance(metrics, HistoricalRiskMetrics)
        self.assertGreater(metrics.volatility_20d, 0.0)
        self.assertGreater(metrics.volatility_252d, 0.0)
        self.assertGreater(metrics.downside_deviation, 0.0)
        self.assertGreaterEqual(metrics.max_drawdown, 0.0)
        self.assertGreater(metrics.var_95_1d, 0.0)
        self.assertGreater(metrics.cvar_95_1d, metrics.var_95_1d)  # CVaR is always >= VaR
        self.assertIn(metrics.liquidity_proxy_tier, ["High", "Moderate", "Low"])

    def test_risk_profile_decomposition(self):
        """Verify multi-factor risk score decomposition into 0-100 scale."""
        metrics = self.engine.compute_historical_risk(self.df_prices, risk_free_rate_pct=7.14)
        profile = self.engine.evaluate_risk_profile(
            historical_metrics=metrics,
            fundamental_evidence={"scorecard": {"solvency_score": 85.0, "overall_fundamental_score": 80.0}},
            technical_evidence={"technical_state": {"trend_state": "Uptrend"}},
        )
        self.assertIsInstance(profile, RiskProfileBreakdown)
        self.assertTrue(0.0 <= profile.overall_risk_score <= 100.0)
        self.assertIn(profile.risk_tier, ["Low Risk", "Moderate Risk", "Elevated Risk", "High Risk", "Extreme Risk"])


    def test_downside_beta_and_stability(self):
        """Verify downside beta and beta stability ratio calculations."""
        # Create synthetic benchmark positively correlated with stock
        dates = pd.date_range("2026-01-01", periods=100, freq="B")
        closes = self.df_prices["close_price"].values
        stock_ret = np.diff(closes) / closes[:-1]
        np.random.seed(123)
        bench_ret = 0.7 * stock_ret + 0.3 * np.random.normal(0.0003, 0.010, len(stock_ret))
        bench_p = 20000.0 * np.cumprod(np.insert(1.0 + bench_ret, 0, 1.0))[:len(dates)]
        df_bench = pd.DataFrame({
            "candle_datetime": dates,
            "close_price": bench_p,
        })
        metrics = self.engine.compute_historical_risk(
            df_prices=self.df_prices,
            df_benchmark=df_bench,
            risk_free_rate_pct=7.14,
        )
        self.assertIsInstance(metrics.downside_beta, float)
        self.assertGreater(metrics.downside_beta, 0.0)
        self.assertIsInstance(metrics.beta_stability_ratio, float)
        self.assertGreater(metrics.beta_stability_ratio, 0.0)


class TestReturnAndSynthesisEngines(unittest.TestCase):
    """Test suite for CAPM hurdle, expected return, scenarios, and opportunity alternatives."""

    def setUp(self):
        self.ret_engine = ReturnEngine(default_erp=5.50)
        self.syn_engine = SynthesisEngine()

    def test_capm_hurdle_and_erp_audit(self):
        """Verify CAPM hurdle rate and ERP provenance metadata."""
        mock_risk_profile = RiskProfileBreakdown(
            overall_risk_score=45.0,
            risk_tier="Moderate Risk",
            market_risk_score=40.0,
            systematic_risk_score=50.0,
            volatility_risk_score=40.0,
            downside_risk_score=40.0,
            drawdown_risk_score=30.0,
            liquidity_risk_score=20.0,
            fundamental_risk_score=35.0,
            technical_risk_score=35.0,
            event_risk_score=30.0,
        )
        hurdle = self.ret_engine.compute_required_hurdle(
            risk_free_rate_pct=7.14,
            beta=1.20,
            risk_profile=mock_risk_profile,
        )
        # Expected CAPM: 7.14 + 1.20 * 5.50 = 7.14 + 6.60 = 13.74%
        self.assertAlmostEqual(hurdle.capm_hurdle_rate, 13.74, places=1)
        self.assertGreaterEqual(hurdle.adjusted_hurdle_rate, hurdle.capm_hurdle_rate)
        
        # ERP Metadata Audit
        self.assertIn("equity_risk_premium", hurdle.erp_metadata)
        self.assertEqual(hurdle.erp_metadata["equity_risk_premium"], 5.50)
        self.assertIn("source", hurdle.erp_metadata)
        self.assertIn("methodology", hurdle.erp_metadata)

    def test_expected_return_contribution_decomposition(self):
        """Verify explainable return decomposition summing to long-term expected return."""
        hist = HistoricalRiskMetrics(
            volatility_20d=18.0, volatility_60d=19.0, volatility_252d=20.0,
            beta_nifty50=1.1, beta_sector=1.0, correlation_nifty50=0.75,
            downside_beta=1.05, beta_stability_ratio=0.95,
            downside_deviation=14.0, max_drawdown=22.0, current_drawdown=5.0,
            var_95_1d=2.1, var_99_1d=3.2, var_95_5d=4.7, cvar_95_1d=2.8, cvar_99_1d=4.1,
            average_daily_volume=300000, liquidity_proxy_tier="High"
        )
        mh = self.ret_engine.compute_multi_horizon_expected_return(
            technical_evidence={"price_forecast": {"expected_forward_return_pct": 2.0}},
            fundamental_evidence={"dupont_analysis": {"roe_latest": 0.20}, "scorecard": {"overall_fundamental_score": 85.0}},
            news_evidence={"net_financial_impact_score": 10.0},
            market_evidence={"sector_forward_bias_20d": {"IT": "Outperform"}},
            historical_metrics=hist,
            risk_free_rate_pct=6.92,
        )
        contribs = mh.long_term_12m.contributions
        self.assertIsNotNone(contribs)
        self.assertAlmostEqual(contribs.baseline_rf_rate, 6.92)
        sum_of_parts = round(
            contribs.baseline_rf_rate
            + contribs.fundamental_anchor_contribution
            + contribs.technical_momentum_contribution
            + contribs.market_regime_contribution
            + contribs.news_catalyst_contribution
            + contribs.risk_penalty_discount,
            2,
        )
        self.assertAlmostEqual(contribs.total_expected_return, sum_of_parts)
        self.assertAlmostEqual(mh.long_term_12m.expected_return_pct, contribs.total_expected_return)

    def test_information_and_omega_ratios(self):
        """Verify Information Ratio and Omega Ratio calculation."""
        dates = pd.date_range("2025-01-01", periods=100, freq="B")
        np.random.seed(99)
        ret_s = np.random.normal(0.001, 0.015, 100)
        ret_b = np.random.normal(0.0005, 0.010, 100)
        df_s = pd.DataFrame({"candle_datetime": dates, "close_price": 1000.0 * np.cumprod(1.0 + ret_s)})
        df_b = pd.DataFrame({"candle_datetime": dates, "close_price": 20000.0 * np.cumprod(1.0 + ret_b)})

        from backend.agents.risk_reward.schema import ExpectedReturnHorizon
        mh = MultiHorizonExpectedReturn(
            short_term_20d=ExpectedReturnHorizon("SHORT_TERM", 20, 2.5, "Baseline", 0.75, -2.0, 5.0),
            medium_term_60d=ExpectedReturnHorizon("MEDIUM_TERM", 60, 5.0, "Sector", 0.70, 0.0, 10.0),
            long_term_12m=ExpectedReturnHorizon("LONG_TERM", 252, 14.5, "Fundamental", 0.80, 5.0, 25.0),
        )
        hist = HistoricalRiskMetrics(
            volatility_20d=18.0, volatility_60d=19.0, volatility_252d=20.0,
            beta_nifty50=1.1, beta_sector=1.0, correlation_nifty50=0.75,
            downside_beta=1.05, beta_stability_ratio=0.95,
            downside_deviation=14.0, max_drawdown=22.0, current_drawdown=5.0,
            var_95_1d=2.1, var_99_1d=3.2, var_95_5d=4.7, cvar_95_1d=2.8, cvar_99_1d=4.1,
            average_daily_volume=300000, liquidity_proxy_tier="High"
        )
        prof = RiskProfileBreakdown(
            overall_risk_score=50.0, risk_tier="Moderate Risk", market_risk_score=40.0,
            systematic_risk_score=50.0, volatility_risk_score=45.0, downside_risk_score=40.0,
            drawdown_risk_score=40.0, liquidity_risk_score=20.0, fundamental_risk_score=40.0,
            technical_risk_score=40.0, event_risk_score=35.0
        )
        hurdle = RequiredReturnHurdle(
            risk_free_rate=6.92, market_equity_risk_premium=5.50, beta=1.1,
            capm_hurdle_rate=12.97, adjusted_hurdle_rate=12.97
        )
        ratios = self.ret_engine.compute_risk_adjusted_metrics(
            multi_horizon=mh,
            historical_metrics=hist,
            risk_profile=prof,
            hurdle=hurdle,
            df_prices=df_s,
            df_benchmark=df_b,
        )
        self.assertIsNotNone(ratios.information_ratio)
        self.assertIsNotNone(ratios.omega_ratio)
        self.assertGreater(ratios.omega_ratio, 0.0)

    def test_scenario_probabilities_sum_to_one(self):
        """Verify Bull, Base, Bear scenario probabilities sum to 1.0."""
        from backend.agents.risk_reward.schema import ExpectedReturnHorizon
        mh = MultiHorizonExpectedReturn(
            short_term_20d=ExpectedReturnHorizon("SHORT_TERM", 20, 2.5, "Baseline", 0.75, -2.0, 5.0),
            medium_term_60d=ExpectedReturnHorizon("MEDIUM_TERM", 60, 5.0, "Sector", 0.70, 0.0, 10.0),
            long_term_12m=ExpectedReturnHorizon("LONG_TERM", 252, 14.5, "Fundamental", 0.80, 5.0, 25.0),
        )
        hist = HistoricalRiskMetrics(
            volatility_20d=18.0, volatility_60d=19.0, volatility_252d=20.0,
            beta_nifty50=1.1, beta_sector=1.0, correlation_nifty50=0.75,
            downside_beta=1.05, beta_stability_ratio=0.95,
            downside_deviation=14.0, max_drawdown=22.0, current_drawdown=5.0,
            var_95_1d=2.1, var_99_1d=3.2, var_95_5d=4.7, cvar_95_1d=2.8, cvar_99_1d=4.1,
            average_daily_volume=300000, liquidity_proxy_tier="High"
        )
        risk_prof = RiskProfileBreakdown(
            overall_risk_score=50.0, risk_tier="Moderate Risk", market_risk_score=40.0,
            systematic_risk_score=50.0, volatility_risk_score=45.0, downside_risk_score=40.0,
            drawdown_risk_score=40.0, liquidity_risk_score=20.0, fundamental_risk_score=40.0,
            technical_risk_score=40.0, event_risk_score=35.0
        )
        alignment = SignalAlignmentSummary(
            fundamental_signal="High Quality", technical_signal="Bullish",
            news_signal="Positive", market_regime_signal="Expansion",
            alignment_level="HIGH_CONVERGENCE", conflict_notes=[], synthesis_narrative="Aligned"
        )

        scenarios = self.syn_engine.generate_scenarios(mh, hist, risk_prof, alignment)
        prob_sum = scenarios.bull_scenario.probability + scenarios.base_scenario.probability + scenarios.bear_scenario.probability
        self.assertAlmostEqual(prob_sum, 1.0, places=2)
        self.assertGreater(scenarios.bull_scenario.expected_return_pct, scenarios.bear_scenario.expected_return_pct)

    def test_find_superior_opportunities(self):
        """Verify peer opportunity detection for same risk / higher return."""
        peers = [
            {
                "symbol": "INFY",
                "company_name": "Infosys Ltd",
                "sector_name": "Information Technology",
                "expected_return_12m": 16.5,
                "beta": 1.05,
                "volatility": 19.5,
                "sortino_ratio": 1.15,
            },
            {
                "symbol": "WIPRO",
                "company_name": "Wipro Ltd",
                "sector_name": "Information Technology",
                "expected_return_12m": 8.0,
                "beta": 1.10,
                "volatility": 24.0,
                "sortino_ratio": 0.40,
            }
        ]
        alternatives = self.syn_engine.find_superior_opportunities(
            current_symbol="TCS",
            current_sector="Information Technology",
            current_er=12.0,
            current_beta=1.02,
            current_vol=19.0,
            current_sortino=0.85,
            peer_records=peers,
        )
        self.assertEqual(len(alternatives), 1)
        self.assertEqual(alternatives[0].symbol, "INFY")
        self.assertEqual(alternatives[0].comparison_type, "HIGHER_RETURN_SAME_RISK")
        self.assertIn("INFY has a higher comparable-basis 12M return estimate", alternatives[0].comparative_advantage_narrative)


class TestRiskRewardAgentIntegration(unittest.TestCase):
    """Integration test suite executing RiskRewardAgent on real PostgreSQL database."""

    @classmethod
    def setUpClass(cls):
        cls.conn = get_connection()
        cls.agent = RiskRewardAgent(connection=cls.conn)
        cls.store = AgentEvidenceStore(connection=cls.conn)

    def test_end_to_end_assessment_on_tcs(self):
        """Execute complete assessment for TCS and verify output persistence and guardrails."""
        report = self.agent.analyze("TCS")
        self.assertIsNotNone(report)
        self.assertEqual(report.symbol, "TCS")
        self.assertIn(report.standalone_attractiveness, ["ATTRACTIVE", "NEUTRAL", "UNATTRACTIVE"])

        # Guardrail check: Absolutely NO BUY/SELL/HOLD
        rep_dict = report.to_dict()
        rep_str = str(rep_dict).upper()
        self.assertNotIn("'BUY'", rep_str)
        self.assertNotIn("'SELL'", rep_str)
        self.assertNotIn("'HOLD'", rep_str)

        # Verify G-Sec rate reference and ERP audit metadata
        self.assertEqual(report.risk_free_rate_ref.instrument, "GSEC")
        self.assertGreater(report.risk_free_rate_ref.rate_percent, 5.0)
        self.assertIn("equity_risk_premium", report.required_return.erp_metadata)
        self.assertEqual(report.required_return.erp_metadata["equity_risk_premium"], 5.50)

        # Verify V1 additions
        self.assertIsNotNone(report.historical_risk.downside_beta)
        self.assertIsNotNone(report.expected_return.long_term_12m.contributions)
        self.assertIsNotNone(report.risk_adjusted_metrics.omega_ratio)

        # Verify persistence in AgentEvidenceStore
        latest = self.store.get_latest_analysis("TCS", "RISK_REWARD")
        self.assertIsNotNone(latest)
        self.assertEqual(latest["entity_id"], "TCS")
        self.assertEqual(latest["agent_type"], "RISK_REWARD")
        self.assertEqual(latest["structured_output"]["symbol"], "TCS")


if __name__ == "__main__":
    unittest.main()
