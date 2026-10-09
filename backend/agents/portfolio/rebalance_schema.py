"""
Portfolio Rebalancing - Data Contracts & Schemas

Defines strongly-typed data structures for:
1. Risk shift detection across holdings and composite portfolio.
2. Risk-driven action candidates (MAINTAIN, REDUCE, EXIT, INCREASE, REALLOCATE_TO_CASH, REPLACE_OPPORTUNITY).
3. Monetary capital reallocation, trade sizing, turnover, and transaction costs.
4. Before vs. after portfolio metric comparisons.
5. Master auditable PortfolioRebalanceReport.
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, Any, List, Optional
from datetime import date, datetime
from enum import Enum


class RebalanceActionType(str, Enum):
    MAINTAIN = "MAINTAIN"
    REDUCE = "REDUCE"
    EXIT = "EXIT"
    INCREASE = "INCREASE"
    REALLOCATE_TO_CASH = "REALLOCATE_TO_CASH"
    REPLACE_OPPORTUNITY = "REPLACE_OPPORTUNITY"


class RiskShiftSeverity(str, Enum):
    BENIGN = "BENIGN"
    MODERATE = "MODERATE"
    ELEVATED = "ELEVATED"
    CRITICAL = "CRITICAL"


@dataclass
class HoldingRiskShift:
    """Detects historical metric shifts between baseline and latest assessments."""
    symbol: str
    company_name: str
    current_weight: float
    baseline_volatility: float
    latest_volatility: float
    volatility_delta: float
    volatility_pct_change: float       # ((latest - baseline) / baseline) * 100
    baseline_downside_beta: float
    latest_downside_beta: float
    downside_beta_delta: float
    downside_beta_pct_change: float    # ((latest - baseline) / baseline) * 100
    baseline_pcr: float                # Percentage Contribution to Risk (%)
    latest_pcr: float
    pcr_delta: float
    expected_alpha_12m: float          # Ex-ante CAPM Alpha (%)
    fundamental_health_trend: str      # 'STABLE', 'IMPROVING', 'DETERIORATING'
    technical_momentum_trend: str      # 'BULLISH', 'CONSOLIDATION', 'BREAKDOWN'
    shift_severity: RiskShiftSeverity
    shift_narrative: str
    thresholds_crossed: List[str] = field(default_factory=list)
    severity_rule_applied: str = ""

    def to_dict(self) -> Dict[str, Any]:
        res = asdict(self)
        res["shift_severity"] = self.shift_severity.value
        return res


@dataclass
class RebalanceActionCandidate:
    """Structured, evidence-backed candidate action for a single holding."""
    symbol: str
    action: RebalanceActionType
    current_weight: float
    recommended_target_weight: float
    weight_change_pct: float           # target_weight - current_weight (percentage points)
    urgency_tier: RiskShiftSeverity
    rationale: str
    supporting_evidence: Dict[str, Any]
    replacement_alternative: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        res = asdict(self)
        res["action"] = self.action.value
        res["urgency_tier"] = self.urgency_tier.value
        return res


@dataclass
class TradeReallocationDetail:
    """Execution trade sizing and cost friction in portfolio currency (INR)."""
    symbol: str
    company_name: str
    current_weight: float
    target_weight: float
    weight_delta: float                # target - current
    current_position_value: float      # Monetary value before rebalance (INR)
    target_position_value: float       # Monetary value after rebalance (INR)
    required_trade_notional: float     # target_position_value - current_position_value (INR)
    trade_direction: str               # 'BUY', 'SELL', 'HOLD'
    trade_value: float                 # Monetary amount to buy/sell (INR)
    estimated_cost: float              # Estimated STT, brokerage, exchange charges (INR)
    post_trade_position_value: float   # Monetary position value post-trade (INR)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PortfolioMetricComparison:
    """Side-by-side audit of current portfolio vs proposed rebalanced portfolio."""
    metric_name: str
    metric_type: str                   # 'FORWARD_LOOKING_EXPECTED' or 'HISTORICAL_REALIZED'
    current_value: float
    proposed_value: float
    delta_value: float
    favorable_direction: str           # 'HIGHER_IS_BETTER' or 'LOWER_IS_BETTER'
    status: str                        # 'IMPROVED', 'WORSENED', 'UNCHANGED'
    improvement_flag: bool
    explanation: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PortfolioRebalanceReport:
    """
    Master Portfolio Rebalance Audit Report.
    Audits risk change detection, proposed actions, capital reallocation, and metric shifts.
    """
    portfolio_id: str
    as_of_date: date
    timestamp: datetime
    total_portfolio_value: float       # In INR
    benchmark_symbol: str
    risk_free_rate: float
    estimated_turnover_pct: float      # Turnover as % of total portfolio
    total_estimated_costs: float       # Total friction in INR
    cash_weight_current: float
    cash_weight_proposed: float
    cash_value_current: float          # In INR
    cash_value_proposed: float         # In INR
    total_buy_notional: float          # Sum of buy notionals (INR)
    total_sell_notional: float         # Sum of sell notionals (INR)
    net_cash_flow: float               # Sells - Buys - Costs (INR)
    post_trade_cash_value: float       # Cash value after buys, sells, friction (INR)
    post_trade_invested_value: float   # Market value of stock holdings post-trade (INR)
    post_trade_portfolio_value: float  # post_trade_cash + post_trade_invested (INR)
    accounting_discrepancy: float      # abs(post_trade_total + friction - initial_total)
    turnover_definition: str
    rebalance_trade_offs_summary: str
    action_candidates: List[RebalanceActionCandidate]
    trade_allocations: List[TradeReallocationDetail]
    risk_shifts: List[HoldingRiskShift]
    metrics_comparison: List[PortfolioMetricComparison]
    sector_exposures_before: Dict[str, float]
    sector_exposures_after: Dict[str, float]
    solver_status: str                 # 'OPTIMAL', 'INFEASIBLE', 'POLICY_PRESERVE_CASH'
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "portfolio_id": self.portfolio_id,
            "as_of_date": self.as_of_date.isoformat(),
            "timestamp": self.timestamp.isoformat(),
            "total_portfolio_value": self.total_portfolio_value,
            "benchmark_symbol": self.benchmark_symbol,
            "risk_free_rate": self.risk_free_rate,
            "estimated_turnover_pct": self.estimated_turnover_pct,
            "total_estimated_costs": self.total_estimated_costs,
            "cash_weight_current": self.cash_weight_current,
            "cash_weight_proposed": self.cash_weight_proposed,
            "cash_value_current": self.cash_value_current,
            "cash_value_proposed": self.cash_value_proposed,
            "total_buy_notional": self.total_buy_notional,
            "total_sell_notional": self.total_sell_notional,
            "net_cash_flow": self.net_cash_flow,
            "post_trade_cash_value": self.post_trade_cash_value,
            "post_trade_invested_value": self.post_trade_invested_value,
            "post_trade_portfolio_value": self.post_trade_portfolio_value,
            "accounting_discrepancy": self.accounting_discrepancy,
            "turnover_definition": self.turnover_definition,
            "rebalance_trade_offs_summary": self.rebalance_trade_offs_summary,
            "action_candidates": [a.to_dict() for a in self.action_candidates],
            "trade_allocations": [t.to_dict() for t in self.trade_allocations],
            "risk_shifts": [r.to_dict() for r in self.risk_shifts],
            "metrics_comparison": [m.to_dict() for m in self.metrics_comparison],
            "sector_exposures_before": self.sector_exposures_before,
            "sector_exposures_after": self.sector_exposures_after,
            "solver_status": self.solver_status,
            "warnings": self.warnings,
        }
