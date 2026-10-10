"""
Unit and Integration Tests for OrchestrationService
"""

import unittest
from datetime import date
from unittest.mock import MagicMock, patch

from backend.orchestrator.schema import WorkflowType, WorkflowStatus
from backend.orchestrator.service import OrchestrationService


class TestOrchestrationService(unittest.TestCase):
    """Test suite for system-wide orchestration workflows."""

    def setUp(self):
        self.orchestrator = OrchestrationService()

    def test_unknown_company_fails_cleanly(self):
        """Verifies that an invalid/unknown company symbol returns FAILED status without crashing."""
        result = self.orchestrator.analyze_company(symbol="INVALID_XYZ_TICKER_999")
        self.assertEqual(result.status, WorkflowStatus.FAILED.value)
        self.assertTrue(len(result.errors) > 0)
        self.assertIn("Unknown company", result.errors[0])
        self.assertIsNotNone(result.run_id)

    def test_construct_portfolio_validates_capital(self):
        """Verifies that non-positive capital returns FAILED status."""
        result = self.orchestrator.construct_portfolio(
            candidate_symbols=["TCS", "RELIANCE"],
            total_capital=-1000.0,
        )
        self.assertEqual(result.status, WorkflowStatus.FAILED.value)
        self.assertIn("capital must be greater than zero", result.errors[0])

    def test_evaluate_portfolio_validates_empty_holdings(self):
        """Verifies that empty holdings dictionary returns FAILED status."""
        result = self.orchestrator.evaluate_portfolio(holdings={})
        self.assertEqual(result.status, WorkflowStatus.FAILED.value)
        self.assertIn("cannot be empty", result.errors[0])

    def test_rebalance_portfolio_validates_capital(self):
        """Verifies that non-positive total portfolio value returns FAILED status."""
        result = self.orchestrator.rebalance_portfolio(
            holdings={"TCS": 0.5, "RELIANCE": 0.5},
            total_portfolio_value=0.0,
        )
        self.assertEqual(result.status, WorkflowStatus.FAILED.value)
        self.assertIn("greater than zero", result.errors[0])

    def test_get_run_nonexistent(self):
        """Verifies that looking up a non-existent run_id returns None."""
        result = self.orchestrator.get_run(run_id="00000000-0000-0000-0000-000000000000")
        self.assertIsNone(result)

    def test_portfolio_construction_workflow_live(self):
        """Tests live portfolio construction workflow using available candidate universe."""
        result = self.orchestrator.construct_portfolio(
            candidate_symbols=["TCS", "RELIANCE", "ITC"],
            total_capital=500_000.0,
            objective="MAX_SHARPE",
            constraints={
                "min_weight": 0.05,
                "max_weight": 0.60,
                "cash_buffer_weight": 0.05,
            },
        )
        self.assertEqual(result.status, WorkflowStatus.COMPLETED.value)
        self.assertIsNotNone(result.data)
        self.assertEqual(result.data["total_capital"], 500_000.0)

        # Verify allocations sum close to 1.0 (including cash)
        total_w = sum(a["target_weight"] for a in result.data["allocations"]) + result.data["cash_weight"]
        self.assertAlmostEqual(total_w, 1.0, places=2)

        # Verify rupee allocations sum close to total_capital
        total_v = sum(a["allocated_value"] for a in result.data["allocations"]) + result.data["cash_value"]
        self.assertAlmostEqual(total_v, 500_000.0, places=1)

        # Verify persistent run lookup
        fetched_run = self.orchestrator.get_run(result.run_id)
        self.assertIsNotNone(fetched_run)
        self.assertEqual(fetched_run.status, WorkflowStatus.COMPLETED.value)

    def test_portfolio_evaluation_workflow_live(self):
        """Tests live portfolio evaluation workflow for known stocks."""
        result = self.orchestrator.evaluate_portfolio(
            holdings={"TCS": 0.50, "RELIANCE": 0.50},
            total_capital=1_000_000.0,
        )
        self.assertEqual(result.status, WorkflowStatus.COMPLETED.value)
        self.assertIsNotNone(result.data)
        self.assertIn("sharpe_ratio", result.data)
        self.assertIn("cagr_annual_return", result.data)
        self.assertIn("holdings", result.data)
        self.assertIn("top_contributors_to_risk", result.data)

        # Verify run persistence
        fetched_run = self.orchestrator.get_run(result.run_id)
        self.assertIsNotNone(fetched_run)
        self.assertEqual(fetched_run.status, WorkflowStatus.COMPLETED.value)

    def test_portfolio_rebalance_workflow_live(self):
        """Tests live risk-driven rebalancing workflow."""
        result = self.orchestrator.rebalance_portfolio(
            holdings={"TCS": 0.60, "RELIANCE": 0.40},
            total_portfolio_value=1_000_000.0,
            constraints={"min_weight": 0.05, "max_weight": 0.50, "cash_buffer_weight": 0.05},
        )
        self.assertEqual(result.status, WorkflowStatus.COMPLETED.value)
        self.assertIsNotNone(result.data)
        self.assertIn("accounting_discrepancy", result.data)
        self.assertAlmostEqual(result.data["accounting_discrepancy"], 0.0, places=2)


if __name__ == "__main__":
    unittest.main()
