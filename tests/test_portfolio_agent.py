"""
Unit and Integration Tests for Portfolio Construction & Evaluation Agent (V1)
"""

import unittest
from datetime import date, datetime
import numpy as np
import pandas as pd

from backend.agents.portfolio.schema import (
    PortfolioConstraints,
    AssetAllocation,
    AlternativeOptimizationSummary,
    PortfolioConstructionReport,
    ConstituentRiskContribution,
    PortfolioEvaluationReport,
)
from backend.agents.portfolio.optimization_engine import OptimizationEngine
from backend.agents.portfolio.evaluation_engine import EvaluationEngine


class TestOptimizationEngine(unittest.TestCase):
    """Test suite for deterministic quantitative optimization solver."""

    def setUp(self):
        self.engine = OptimizationEngine()
        self.symbols = ["STOCK_A", "STOCK_B", "STOCK_C"]
        self.sector_map = {
            "STOCK_A": "IT",
            "STOCK_B": "IT",
            "STOCK_C": "Banking",
        }
        # Expected returns in percent
        self.mu = np.array([18.0, 14.0, 10.0])
        # Annualized covariance matrix in percent variance:
        # STOCK_A: vol=20% (var=400), STOCK_B: vol=15% (var=225), STOCK_C: vol=10% (var=100)
        # Low cross-correlations
        self.cov = np.array([
            [400.0, 60.0, 30.0],
            [60.0, 225.0, 20.0],
            [30.0, 20.0, 100.0],
        ])
        self.rf = 7.0

    def test_minimum_volatility_allocation(self):
        """Verify that Minimum Volatility assigns largest weight to lowest variance asset."""
        constraints = PortfolioConstraints(min_weight=0.0, max_weight=1.0, max_sector_weight=1.0)
        res = self.engine.optimize(
            symbols=self.symbols,
            expected_returns=self.mu,
            covariance_matrix=self.cov,
            sector_map=self.sector_map,
            constraints=constraints,
            risk_free_rate=self.rf,
            objective="MIN_VOLATILITY",
        )
        weights = res["weights"]
        self.assertEqual(res["objective"], "MIN_VOLATILITY")
        self.assertAlmostEqual(sum(weights.values()), 1.0, places=3)
        # STOCK_C has lowest variance (100) -> should have highest weight
        self.assertGreater(weights["STOCK_C"], weights["STOCK_A"])
        self.assertGreater(weights["STOCK_C"], weights["STOCK_B"])
        self.assertLess(res["expected_volatility"], 15.0)

    def test_maximum_sharpe_allocation(self):
        """Verify that Maximum Sharpe favors higher excess-return-to-risk assets."""
        constraints = PortfolioConstraints(min_weight=0.0, max_weight=1.0, max_sector_weight=1.0)
        res = self.engine.optimize(
            symbols=self.symbols,
            expected_returns=self.mu,
            covariance_matrix=self.cov,
            sector_map=self.sector_map,
            constraints=constraints,
            risk_free_rate=self.rf,
            objective="MAX_SHARPE",
        )
        weights = res["weights"]
        self.assertEqual(res["objective"], "MAX_SHARPE")
        self.assertAlmostEqual(sum(weights.values()), 1.0, places=3)
        self.assertGreater(res["sharpe_ratio"], 0.0)

    def test_risk_parity_allocation(self):
        """Verify that Risk Parity (Equal Risk Contribution) balances percentage risk contributions."""
        constraints = PortfolioConstraints(min_weight=0.0, max_weight=1.0, max_sector_weight=1.0)
        res = self.engine.optimize(
            symbols=self.symbols,
            expected_returns=self.mu,
            covariance_matrix=self.cov,
            sector_map=self.sector_map,
            constraints=constraints,
            risk_free_rate=self.rf,
            objective="RISK_PARITY",
        )
        pcr = res["percentage_risk_contributions"]
        # In a 3-asset equal risk contribution portfolio, each asset contributes ~1/3 of total risk
        for sym in self.symbols:
            self.assertAlmostEqual(pcr[sym], 1.0 / 3.0, delta=0.05)

    def test_equal_weight_baseline(self):
        """Verify 1/N baseline allocation."""
        constraints = PortfolioConstraints(min_weight=0.0, max_weight=1.0, max_sector_weight=1.0)
        res = self.engine.optimize(
            symbols=self.symbols,
            expected_returns=self.mu,
            covariance_matrix=self.cov,
            sector_map=self.sector_map,
            constraints=constraints,
            risk_free_rate=self.rf,
            objective="EQUAL_WEIGHT",
        )
        weights = res["weights"]
        for sym in self.symbols:
            self.assertAlmostEqual(weights[sym], 1.0 / 3.0, places=2)

    def test_position_bounds_enforced(self):
        """Verify maximum and minimum position bounds are strictly respected."""
        min_w = 0.15
        max_w = 0.45
        constraints = PortfolioConstraints(min_weight=min_w, max_weight=max_w, max_sector_weight=1.0)
        res = self.engine.optimize(
            symbols=self.symbols,
            expected_returns=self.mu,
            covariance_matrix=self.cov,
            sector_map=self.sector_map,
            constraints=constraints,
            risk_free_rate=self.rf,
            objective="MAX_SHARPE",
        )
        weights = res["weights"]
        for sym, w in weights.items():
            self.assertGreaterEqual(w, min_w - 1e-4)
            self.assertLessEqual(w, max_w + 1e-4)

    def test_sector_cap_enforced(self):
        """Verify sector concentration cap is strictly respected."""
        # STOCK_A and STOCK_B are both in IT sector. Cap IT to 0.40 total.
        constraints = PortfolioConstraints(
            min_weight=0.0,
            max_weight=1.0,
            sector_caps={"IT": 0.40},
        )
        res = self.engine.optimize(
            symbols=self.symbols,
            expected_returns=self.mu,
            covariance_matrix=self.cov,
            sector_map=self.sector_map,
            constraints=constraints,
            risk_free_rate=self.rf,
            objective="MAX_SHARPE",
        )
        weights = res["weights"]
        it_total = weights["STOCK_A"] + weights["STOCK_B"]
        self.assertLessEqual(it_total, 0.40 + 1e-3)

    def test_target_cash_allocation(self):
        """Verify cash buffer leaves remaining capital invested."""
        constraints = PortfolioConstraints(
            min_weight=0.0,
            max_weight=1.0,
            max_sector_weight=1.0,
            target_cash_weight=0.15,
        )
        res = self.engine.optimize(
            symbols=self.symbols,
            expected_returns=self.mu,
            covariance_matrix=self.cov,
            sector_map=self.sector_map,
            constraints=constraints,
            risk_free_rate=self.rf,
            objective="MAX_SHARPE",
        )
        weights = res["weights"]
        invested = sum(weights.values())
        self.assertAlmostEqual(invested, 0.85, places=2)

    def test_infeasible_constraint_relaxation(self):
        """Verify engine gracefully relaxes infeasible constraints without error."""
        # 3 assets * 0.50 min_weight = 1.50 > 1.0 (infeasible)
        constraints = PortfolioConstraints(min_weight=0.50, max_weight=0.20)
        res = self.engine.optimize(
            symbols=self.symbols,
            expected_returns=self.mu,
            covariance_matrix=self.cov,
            sector_map=self.sector_map,
            constraints=constraints,
            risk_free_rate=self.rf,
            objective="MAX_SHARPE",
        )
        self.assertAlmostEqual(sum(res["weights"].values()), 1.0, places=2)


class TestEvaluationEngine(unittest.TestCase):
    """Test suite for backward-looking historical portfolio audit engine."""

    def setUp(self):
        self.engine = EvaluationEngine(trading_days=252)
        np.random.seed(42)
        n_days = 252
        dates = pd.date_range("2026-01-01", periods=n_days, freq="B")

        # Generate realistic returns
        r_a = np.random.normal(0.0008, 0.015, n_days)
        r_b = np.random.normal(0.0006, 0.012, n_days)
        r_c = np.random.normal(0.0004, 0.009, n_days)
        r_bench = np.random.normal(0.0005, 0.010, n_days)

        self.df_returns = pd.DataFrame(
            {"STOCK_A": r_a, "STOCK_B": r_b, "STOCK_C": r_c},
            index=dates,
        )
        self.series_bench = pd.Series(r_bench, index=dates)
        self.weights = {"STOCK_A": 0.40, "STOCK_B": 0.40, "STOCK_C": 0.20}
        self.sector_map = {"STOCK_A": "IT", "STOCK_B": "IT", "STOCK_C": "Banking"}

    def test_complete_portfolio_evaluation(self):
        """Verify performance metrics, ratios, drawdowns, tail risk, and PCR attribution."""
        rep = self.engine.evaluate(
            portfolio_id="TEST_PORTFOLIO",
            weights=self.weights,
            df_returns=self.df_returns,
            series_bench_returns=self.series_bench,
            risk_free_rate_pct=7.14,
            sector_map=self.sector_map,
            as_of_date=date(2026, 10, 5),
            benchmark_symbol="NIFTY 50",
        )

        self.assertIsInstance(rep, PortfolioEvaluationReport)
        self.assertEqual(rep.portfolio_id, "TEST_PORTFOLIO")
        self.assertEqual(rep.observation_sessions, 252)
        self.assertGreater(rep.annualized_volatility, 0.0)
        self.assertGreater(rep.tracking_error, 0.0)
        self.assertGreaterEqual(rep.max_drawdown, 0.0)
        self.assertGreaterEqual(rep.var_95_1d, 0.0)
        self.assertGreaterEqual(rep.var_99_1d, rep.var_95_1d)
        self.assertGreaterEqual(rep.cvar_95_1d, rep.var_95_1d)
        self.assertIsNotNone(rep.cagr_annual_return)
        self.assertIsNotNone(rep.benchmark_cagr_annual_return)

        # Check concentration metrics: HHI = 0.4^2 + 0.4^2 + 0.2^2 = 0.16 + 0.16 + 0.04 = 0.36
        self.assertAlmostEqual(rep.herfindahl_index, 0.36, delta=0.01)
        # ENC = 1 / 0.36 = 2.78
        self.assertAlmostEqual(rep.effective_number_of_assets, 2.78, delta=0.05)

        # Check holdings and PCR sum = 100%
        self.assertEqual(len(rep.holdings), 3)
        total_pcr = sum(h.percentage_contribution_to_risk for h in rep.holdings)
        self.assertAlmostEqual(total_pcr, 100.0, delta=1.0)

        # Check sector exposures: IT = 0.80, Banking = 0.20
        self.assertAlmostEqual(rep.sector_exposures["IT"], 0.80, places=2)
        self.assertAlmostEqual(rep.sector_exposures["Banking"], 0.20, places=2)

        # Check contributors lists
        self.assertEqual(len(rep.top_contributors_to_return), 3)
        self.assertEqual(len(rep.top_contributors_to_risk), 3)


if __name__ == "__main__":
    unittest.main()
