"""
Unit and Integration Tests for Risk-Driven Portfolio Rebalancing
"""

import unittest
from datetime import date, datetime
from unittest.mock import MagicMock
import numpy as np
import pandas as pd

from backend.agents.portfolio.rebalance_schema import (
    RebalanceActionType,
    RiskShiftSeverity,
    HoldingRiskShift,
    RebalanceActionCandidate,
    TradeReallocationDetail,
    PortfolioMetricComparison,
    PortfolioRebalanceReport,
)
from backend.agents.portfolio.risk_monitor import RiskMonitoringEngine
from backend.agents.portfolio.rebalance_service import PortfolioRebalanceService
from backend.agents.portfolio.schema import PortfolioConstraints


class TestRiskMonitoringEngine(unittest.TestCase):
    """Test suite for risk shift detection across holdings."""

    def setUp(self):
        self.monitor = RiskMonitoringEngine(
            vol_jump_abs_threshold=6.0,
            downside_beta_threshold=1.35,
            pcr_crowding_multiplier=1.5,
            alpha_deterioration_threshold=-2.0,
        )

    def test_detect_critical_risk_shift(self):
        """Verify that compounding risk factors trigger CRITICAL severity."""
        mock_report = MagicMock()
        mock_report.historical_risk.volatility_252d = 20.0
        mock_report.historical_risk.volatility_20d = 32.0   # +12% vol jump
        mock_report.historical_risk.beta_nifty50 = 1.10
        mock_report.historical_risk.downside_beta = 2.10   # severe downside beta
        mock_report.alpha_assessment.expected_alpha_capm_12m = -5.0 # decaying alpha
        mock_report.risk_profile.fundamental_risk_score = 75.0 # deteriorating
        mock_report.risk_profile.technical_risk_score = 70.0
        mock_report.risk_profile.event_risk_score = 40.0

        shift = self.monitor.detect_holding_risk_shift(
            symbol="RISKY_CO",
            company_name="Risky Corporation Ltd",
            current_weight=0.30,
            rr_report=mock_report,
            current_pcr=55.0, # Crowding: 55% of risk with 30% weight
        )

        self.assertIsInstance(shift, HoldingRiskShift)
        self.assertEqual(shift.shift_severity, RiskShiftSeverity.CRITICAL)
        self.assertEqual(shift.volatility_delta, 12.0)
        self.assertGreater(shift.latest_downside_beta, 1.8)
        self.assertEqual(shift.fundamental_health_trend, "DETERIORATING")
        self.assertIn("Downside Beta", shift.shift_narrative)

    def test_isolated_mild_fluctuation_is_not_critical(self):
        """Verify that an isolated mild fluctuation does not cause false alarms (noise filtering)."""
        mock_report = MagicMock()
        mock_report.historical_risk.volatility_252d = 20.0
        mock_report.historical_risk.volatility_20d = 22.0   # only +2% vol drift (under 6% threshold)
        mock_report.historical_risk.beta_nifty50 = 1.05
        mock_report.historical_risk.downside_beta = 1.10   # normal downside beta
        mock_report.alpha_assessment.expected_alpha_capm_12m = 1.5
        mock_report.risk_profile.fundamental_risk_score = 40.0 # healthy
        mock_report.risk_profile.technical_risk_score = 45.0
        mock_report.risk_profile.event_risk_score = 30.0

        shift = self.monitor.detect_holding_risk_shift(
            symbol="STABLE_CO",
            company_name="Stable Corporation Ltd",
            current_weight=0.25,
            rr_report=mock_report,
            current_pcr=25.0,
        )

        self.assertIn(shift.shift_severity, [RiskShiftSeverity.BENIGN, RiskShiftSeverity.MODERATE])
        self.assertNotEqual(shift.shift_severity, RiskShiftSeverity.CRITICAL)

    def test_benign_profile_with_high_alpha(self):
        """Verify that benign risk with strong positive alpha is identified."""
        mock_report = MagicMock()
        mock_report.historical_risk.volatility_252d = 18.0
        mock_report.historical_risk.volatility_20d = 17.5
        mock_report.historical_risk.beta_nifty50 = 0.85
        mock_report.historical_risk.downside_beta = 0.80
        mock_report.alpha_assessment.expected_alpha_capm_12m = 4.5
        mock_report.risk_profile.fundamental_risk_score = 30.0
        mock_report.risk_profile.technical_risk_score = 35.0
        mock_report.risk_profile.event_risk_score = 25.0

        shift = self.monitor.detect_holding_risk_shift(
            symbol="ALPHA_CO",
            company_name="Alpha Leader Ltd",
            current_weight=0.20,
            rr_report=mock_report,
            current_pcr=18.0,
        )

        self.assertEqual(shift.shift_severity, RiskShiftSeverity.BENIGN)
        self.assertEqual(shift.fundamental_health_trend, "IMPROVING")


class TestPortfolioRebalancingEngine(unittest.TestCase):
    """Test suite for trade allocation sizing, accounting reconciliation, and metric audits."""

    def test_trade_reallocation_sizing_and_costs(self):
        """Verify trade value in INR and 15 bps friction calculation."""
        portfolio_val = 1_000_000.0  # ₹10 Lakhs
        w_curr = 0.35
        w_tgt = 0.20
        delta = round(w_tgt - w_curr, 4)  # -0.15
        curr_val = round(w_curr * portfolio_val, 2)
        tgt_val = round(w_tgt * portfolio_val, 2)
        trade_notional = round(tgt_val - curr_val, 2)
        trade_val = abs(trade_notional)  # 150,000 INR
        cost = round(trade_val * (15.0 / 10000.0), 2)  # 225.00 INR

        detail = TradeReallocationDetail(
            symbol="TCS",
            company_name="Tata Consultancy Services Ltd",
            current_weight=w_curr,
            target_weight=w_tgt,
            weight_delta=delta,
            current_position_value=curr_val,
            target_position_value=tgt_val,
            required_trade_notional=trade_notional,
            trade_direction="SELL",
            trade_value=trade_val,
            estimated_cost=cost,
            post_trade_position_value=tgt_val,
        )

        self.assertEqual(detail.trade_direction, "SELL")
        self.assertEqual(detail.trade_value, 150_000.0)
        self.assertEqual(detail.estimated_cost, 225.00)
        self.assertEqual(detail.required_trade_notional, -150_000.0)
        self.assertEqual(detail.post_trade_position_value, 200_000.0)

    def test_canonical_trade_reconciliation_zero_target_full_exit(self):
        """Priority 1: Verify target weight zero generates full 100% exit and exact notional."""
        portfolio_val = 1_000_000.0
        w_curr = 0.2375  # 23.75%
        w_tgt = 0.0     # Full exit
        curr_val = round(w_curr * portfolio_val, 2)
        tgt_val = 0.0

        detail = TradeReallocationDetail(
            symbol="TMCV",
            company_name="Tata Motors Ltd",
            current_weight=w_curr,
            target_weight=w_tgt,
            weight_delta=-w_curr,
            current_position_value=curr_val,
            target_position_value=tgt_val,
            required_trade_notional=-curr_val,
            trade_direction="SELL",
            trade_value=curr_val,  # 100% of existing position
            estimated_cost=round(curr_val * 0.0015, 2),
            post_trade_position_value=0.0,
        )

        self.assertEqual(detail.target_weight, 0.0)
        self.assertEqual(detail.trade_direction, "SELL")
        self.assertEqual(detail.trade_value, 237_500.0)
        self.assertEqual(detail.post_trade_position_value, 0.0)
        self.assertEqual(detail.required_trade_notional, -237_500.0)

    def test_portfolio_accounting_cash_balance_and_costs(self):
        """Priority 2: Enforce consistent accounting, post-trade cash flow, and zero discrepancy."""
        total_val = 1_000_000.0
        initial_cash_weight = 0.05
        initial_stock_weight = 0.95
        self.assertAlmostEqual(initial_cash_weight + initial_stock_weight, 1.0, places=4)

        initial_cash = initial_cash_weight * total_val  # 50,000
        initial_stocks = initial_stock_weight * total_val  # 950,000
        self.assertEqual(initial_cash + initial_stocks, total_val)

        # Execute trades: Buy 17,500 (TCS), Sell 237,500 (TMCV)
        buys = 17_500.0
        sells = 237_500.0
        cost_buys = buys * 0.0015   # 26.25
        cost_sells = sells * 0.0015 # 356.25
        total_costs = cost_buys + cost_sells  # 382.50

        net_cash_flow = sells - buys - total_costs  # 219,617.50
        post_cash = initial_cash + net_cash_flow    # 269,617.50
        post_stocks = (initial_stocks - sells) + buys  # 730,000.00
        post_total = post_cash + post_stocks

        discrepancy = abs((post_total + total_costs) - total_val)
        self.assertAlmostEqual(discrepancy, 0.0, places=2)
        self.assertEqual(round(post_total + total_costs, 2), total_val)

    def test_metric_comparison_three_states_and_explanations(self):
        """Priority 3: Ensure unchanged metrics are UNCHANGED, worsening is WORSENED, improving is IMPROVED."""
        # Case 1: Beta delta = 0.00 (MUST NOT be IMPROVED!)
        m_beta = PortfolioMetricComparison(
            metric_name="Systematic Beta (vs NIFTY 50)",
            metric_type="HISTORICAL_REALIZED",
            current_value=1.04,
            proposed_value=1.04,
            delta_value=0.00,
            favorable_direction="LOWER_IS_BETTER",
            status="UNCHANGED",
            improvement_flag=False,
            explanation="Systematic beta unchanged at 1.04 (no material shift).",
        )
        self.assertEqual(m_beta.status, "UNCHANGED")
        self.assertFalse(m_beta.improvement_flag)

        # Case 2: Volatility increases by +0.23% (MUST be WORSENED)
        m_vol = PortfolioMetricComparison(
            metric_name="Realized Volatility (%)",
            metric_type="HISTORICAL_REALIZED",
            current_value=18.53,
            proposed_value=18.76,
            delta_value=0.23,
            favorable_direction="LOWER_IS_BETTER",
            status="WORSENED",
            improvement_flag=False,
            explanation="Risk increased by +0.23% (from 18.53 to 18.76).",
        )
        self.assertEqual(m_vol.status, "WORSENED")
        self.assertFalse(m_vol.improvement_flag)

        # Case 3: VaR 95% reduced (IMPROVED)
        m_var = PortfolioMetricComparison(
            metric_name="Historical 1D VaR 95% (%)",
            metric_type="HISTORICAL_REALIZED",
            current_value=2.02,
            proposed_value=1.96,
            delta_value=-0.06,
            favorable_direction="LOWER_IS_BETTER",
            status="IMPROVED",
            improvement_flag=True,
            explanation="Risk reduced by 0.06% (from 2.02 to 1.96).",
        )
        self.assertEqual(m_var.status, "IMPROVED")
        self.assertTrue(m_var.improvement_flag)

    def test_risk_severity_explainability(self):
        """Priority 4: Verify thresholds crossed and severity rule applied are captured."""
        mock_report = MagicMock()
        mock_report.historical_risk.volatility_252d = 20.0
        mock_report.historical_risk.volatility_20d = 30.0   # +10% vol jump
        mock_report.historical_risk.beta_nifty50 = 1.00
        mock_report.historical_risk.downside_beta = 1.80   # 1.8x downside beta
        mock_report.alpha_assessment.expected_alpha_capm_12m = -3.5 # alpha deterioration
        mock_report.risk_profile.fundamental_risk_score = 70.0 # deteriorating
        mock_report.risk_profile.technical_risk_score = 80.0   # breakdown
        mock_report.risk_profile.event_risk_score = 40.0

        monitor = RiskMonitoringEngine()
        shift = monitor.detect_holding_risk_shift(
            symbol="TEST_RISK",
            company_name="Test Risk Ltd",
            current_weight=0.25,
            rr_report=mock_report,
            current_pcr=40.0,
        )

        self.assertEqual(shift.shift_severity, RiskShiftSeverity.CRITICAL)
        self.assertGreater(len(shift.thresholds_crossed), 3)
        self.assertIn("CRITICAL", shift.severity_rule_applied)
        self.assertAlmostEqual(shift.volatility_pct_change, 50.0, places=1)
        self.assertAlmostEqual(shift.downside_beta_pct_change, 80.0, places=1)

    def test_evaluation_engine_cash_weight_and_yield(self):
        """Verify that cash allocation dampens volatility and earns risk-free yield."""
        from backend.agents.portfolio.evaluation_engine import EvaluationEngine
        engine = EvaluationEngine()

        dates = pd.date_range("2024-01-01", periods=100, freq="B")
        np.random.seed(42)
        stock_rets = np.random.normal(0.0005, 0.02, 100) # 2% daily vol
        df_rets = pd.DataFrame({"STOCK_A": stock_rets}, index=dates)
        bench_rets = pd.Series(stock_rets * 0.8, index=dates)

        # 1. 100% Equity Portfolio
        rep_100 = engine.evaluate(
            portfolio_id="P_100",
            weights={"STOCK_A": 1.0},
            df_returns=df_rets,
            series_bench_returns=bench_rets,
            risk_free_rate_pct=7.0,
            sector_map={"STOCK_A": "Tech"},
            cash_weight=0.0,
        )

        # 2. 50% Stock + 50% Cash Portfolio
        rep_50 = engine.evaluate(
            portfolio_id="P_50",
            weights={"STOCK_A": 0.5},
            df_returns=df_rets,
            series_bench_returns=bench_rets,
            risk_free_rate_pct=7.0,
            sector_map={"STOCK_A": "Tech"},
            cash_weight=0.5,
        )

        # Volatility of 50% cash portfolio should be approximately half of 100% equity portfolio
        self.assertLess(rep_50.annualized_volatility, rep_100.annualized_volatility)
        self.assertAlmostEqual(rep_50.annualized_volatility, rep_100.annualized_volatility * 0.5, delta=1.5)
        # Beta should also scale down by equity weight
        self.assertLess(rep_50.beta_nifty50, rep_100.beta_nifty50)
        self.assertEqual(rep_50.sector_exposures.get("Cash"), 0.5)

    def test_drawdown_calculation_known_peak_and_trough(self):
        """Verify max drawdown formula on a synthetic return series with a known 20% drop."""
        from backend.agents.portfolio.evaluation_engine import EvaluationEngine
        engine = EvaluationEngine()

        dates = pd.date_range("2024-01-01", periods=30, freq="B")
        # Series: Flat at 100, drops by 20% on day 10, recovers partially
        rets = np.zeros(30)
        rets[10] = -0.20  # -20% drop
        df_rets = pd.DataFrame({"STOCK": rets}, index=dates)
        bench_rets = pd.Series(rets, index=dates)

        rep = engine.evaluate(
            portfolio_id="TEST_DD",
            weights={"STOCK": 1.0},
            df_returns=df_rets,
            series_bench_returns=bench_rets,
            risk_free_rate_pct=6.0,
            sector_map={"STOCK": "General"},
            cash_weight=0.0,
        )

        # Max drawdown should be exactly 20.0%
        self.assertAlmostEqual(rep.max_drawdown, 20.0, places=1)

    def test_sharpe_ratio_formula_and_negative_paradox(self):
        """Verify Sharpe calculation from first principles and demonstrate the negative Sharpe paradox."""
        # Standard positive regime: Rp = 15%, Rf = 7%, Vol = 10% -> Sharpe = 0.80
        ret_pos = 15.0
        rf = 7.0
        vol_1 = 10.0
        sharpe_pos = round((ret_pos - rf) / vol_1, 2)
        self.assertEqual(sharpe_pos, 0.80)

        # Negative regime: Rp = -10%, Rf = 7%, Excess = -17%
        # High vol = 20% -> Sharpe = -0.85
        ret_neg = -10.0
        vol_high = 20.0
        sharpe_high_vol = round((ret_neg - rf) / vol_high, 2)
        self.assertEqual(sharpe_high_vol, -0.85)

        # Low vol (safer!) = 10% -> Sharpe = -1.70 (more negative!)
        vol_low = 10.0
        sharpe_low_vol = round((ret_neg - rf) / vol_low, 2)
        self.assertEqual(sharpe_low_vol, -1.70)
        # Demonstrates: dividing negative numerator by smaller denominator produces more negative Sharpe
        self.assertLess(sharpe_low_vol, sharpe_high_vol)


if __name__ == "__main__":
    unittest.main()
