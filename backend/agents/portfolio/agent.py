"""
Portfolio Construction & Evaluation Agent - Master Agent

Unified domain orchestrator exposing two independently callable services:
1. Portfolio Construction Service: Optimal forward-looking allocation under constraints.
2. Portfolio Evaluation Service: Backward-looking historical performance, tail risk, and benchmark audit.

Strict Guardrails:
- Deterministic mathematical execution (SciPy SLSQP + vectorized NumPy/Pandas).
- No Buy/Sell/Hold advice or live trading execution.
- No look-ahead leakage past as_of_date.
"""

import logging
from datetime import date
from typing import Dict, Any, List, Optional

from backend.database.connection import get_connection
from backend.agents.portfolio.schema import (
    PortfolioConstraints,
    PortfolioConstructionReport,
    PortfolioEvaluationReport,
)
from backend.agents.portfolio.rebalance_schema import PortfolioRebalanceReport
from backend.agents.portfolio.construction_service import PortfolioConstructionService
from backend.agents.portfolio.evaluation_service import PortfolioEvaluationService
from backend.agents.portfolio.rebalance_service import PortfolioRebalanceService

logger = logging.getLogger(__name__)


class PortfolioAgent:
    """Master agent for Portfolio Construction, Evaluation, and Risk-Driven Rebalancing."""

    def __init__(self, connection=None, auto_orchestrate: bool = True):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()
        self.construction_service = PortfolioConstructionService(
            connection=self.connection,
            auto_orchestrate=auto_orchestrate,
        )
        self.evaluation_service = PortfolioEvaluationService(
            connection=self.connection,
        )
        self.rebalance_service = PortfolioRebalanceService(
            connection=self.connection,
            auto_orchestrate=auto_orchestrate,
        )

    def construct(
        self,
        universe: List[str],
        objective: str = "MAX_SHARPE",
        constraints: Optional[PortfolioConstraints] = None,
        current_holdings: Optional[Dict[str, float]] = None,
        as_of_date: Optional[date] = None,
        portfolio_id: str = "OPTIMIZED_PORTFOLIO",
        benchmark_symbol: str = "NIFTY 50",
    ) -> PortfolioConstructionReport:
        """
        Constructs an optimal portfolio allocation from a candidate universe.
        """
        return self.construction_service.construct_portfolio(
            universe=universe,
            objective=objective,
            constraints=constraints,
            current_holdings=current_holdings,
            as_of_date=as_of_date,
            portfolio_id=portfolio_id,
            benchmark_symbol=benchmark_symbol,
        )

    def evaluate(
        self,
        holdings: Dict[str, float],
        as_of_date: Optional[date] = None,
        portfolio_id: str = "CUSTOM_PORTFOLIO",
        benchmark_symbol: str = "NIFTY 50",
    ) -> PortfolioEvaluationReport:
        """
        Evaluates historical performance, risk attribution, and benchmark comparison for holdings.
        """
        return self.evaluation_service.evaluate_portfolio(
            holdings=holdings,
            as_of_date=as_of_date,
            portfolio_id=portfolio_id,
            benchmark_symbol=benchmark_symbol,
        )

    def rebalance(
        self,
        holdings: Dict[str, float],
        total_portfolio_value: float = 1_000_000.0,
        constraints: Optional[PortfolioConstraints] = None,
        candidate_universe: Optional[List[str]] = None,
        as_of_date: Optional[date] = None,
        portfolio_id: str = "REBALANCED_PORTFOLIO",
        benchmark_symbol: str = "NIFTY 50",
    ) -> PortfolioRebalanceReport:
        """
        Monitors holding risk shifts and executes risk-driven capital reallocation.
        """
        return self.rebalance_service.rebalance_portfolio(
            holdings=holdings,
            total_portfolio_value=total_portfolio_value,
            constraints=constraints,
            candidate_universe=candidate_universe,
            as_of_date=as_of_date,
            portfolio_id=portfolio_id,
            benchmark_symbol=benchmark_symbol,
        )

    def close(self):
        """Closes all underlying resources."""
        self.construction_service.close()
        self.evaluation_service.close()
        self.rebalance_service.close()
        if not self._external_conn and self.connection and getattr(self.connection, "closed", 0) == 0:
            self.connection.close()
