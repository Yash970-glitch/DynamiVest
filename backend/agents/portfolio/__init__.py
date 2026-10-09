"""
Portfolio Construction & Evaluation Agent Package

Provides:
- PortfolioAgent (Master Agent)
- PortfolioConstructionService
- PortfolioEvaluationService
- OptimizationEngine
- EvaluationEngine
- PortfolioConstraints, AssetAllocation, PortfolioConstructionReport, PortfolioEvaluationReport
"""

from backend.agents.portfolio.schema import (
    PortfolioConstraints,
    AssetAllocation,
    AlternativeOptimizationSummary,
    PortfolioConstructionReport,
    ConstituentRiskContribution,
    PortfolioEvaluationReport,
)
from backend.agents.portfolio.rebalance_schema import (
    RebalanceActionType,
    RiskShiftSeverity,
    HoldingRiskShift,
    RebalanceActionCandidate,
    TradeReallocationDetail,
    PortfolioMetricComparison,
    PortfolioRebalanceReport,
)
from backend.agents.portfolio.optimization_engine import OptimizationEngine
from backend.agents.portfolio.evaluation_engine import EvaluationEngine
from backend.agents.portfolio.risk_monitor import RiskMonitoringEngine
from backend.agents.portfolio.construction_service import PortfolioConstructionService
from backend.agents.portfolio.evaluation_service import PortfolioEvaluationService
from backend.agents.portfolio.rebalance_service import PortfolioRebalanceService
from backend.agents.portfolio.agent import PortfolioAgent

__all__ = [
    "PortfolioConstraints",
    "AssetAllocation",
    "AlternativeOptimizationSummary",
    "PortfolioConstructionReport",
    "ConstituentRiskContribution",
    "PortfolioEvaluationReport",
    "RebalanceActionType",
    "RiskShiftSeverity",
    "HoldingRiskShift",
    "RebalanceActionCandidate",
    "TradeReallocationDetail",
    "PortfolioMetricComparison",
    "PortfolioRebalanceReport",
    "OptimizationEngine",
    "EvaluationEngine",
    "RiskMonitoringEngine",
    "PortfolioConstructionService",
    "PortfolioEvaluationService",
    "PortfolioRebalanceService",
    "PortfolioAgent",
]
