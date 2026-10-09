"""
Portfolio Construction & Evaluation Agent - Data Contracts and Schema

Defines structured, machine-readable contracts for:
1. Portfolio constraints and configuration.
2. Construction allocations, rebalance trade deltas, and alternative optimization comparisons.
3. Historical evaluation metrics, risk contributions, concentration, and benchmark analysis.
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, Any, List, Optional
from datetime import date, datetime


@dataclass
class PortfolioConstraints:
    """Configurable constraints for portfolio optimization."""
    min_weight: float = 0.0          # Non-negative long-only default (e.g. 0.02 = 2% min per asset)
    max_weight: float = 0.30         # Maximum position cap (e.g. 0.30 = max 30% per asset)
    max_sector_weight: float = 0.40  # Maximum concentration per sector (e.g. max 40% in IT)
    target_cash_weight: float = 0.0  # Optional cash allocation buffer (0.0 to 0.50)
    sector_caps: Dict[str, float] = field(default_factory=dict)  # Custom sector overrides

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AssetAllocation:
    """Recommended target allocation for an individual constituent."""
    symbol: str
    company_name: str
    company_id: int
    sector_name: str
    target_weight: float           # Optimized weight w_i (0.0 to 1.0)
    current_weight: float = 0.0    # Prior weight before rebalancing
    trade_delta_weight: float = 0.0 # target_weight - current_weight
    expected_return_12m: float = 0.0 # Security-level 12M expected return from Risk & Reward
    annualized_volatility: float = 0.0
    beta_nifty50: float = 1.0
    percentage_risk_contribution: float = 0.0 # PCR: % contribution to total portfolio variance

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AlternativeOptimizationSummary:
    """Comparison against alternative optimization objectives."""
    objective: str                 # 'MAX_SHARPE', 'MIN_VOLATILITY', 'RISK_PARITY', 'EQUAL_WEIGHT'
    expected_return: float
    expected_volatility: float
    sharpe_ratio: float
    diversification_ratio: float
    weights: Dict[str, float]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PortfolioConstructionReport:
    """
    Master Portfolio Construction Output Contract.
    Captures optimal weights, expected risk-return profile, and rebalance execution guidance.
    """
    portfolio_id: str
    as_of_date: date
    timestamp: datetime
    objective: str                 # 'MAX_SHARPE', 'MIN_VOLATILITY', 'RISK_PARITY', 'EQUAL_WEIGHT'
    risk_free_rate: float
    benchmark_symbol: str
    expected_annual_return: float  # Weighted expected return (%)
    expected_annual_volatility: float # Annualized portfolio volatility w^T Sigma w (%)
    expected_sharpe_ratio: float
    effective_number_of_assets: float # ENC = 1 / sum(w_i^2)
    herfindahl_index: float        # HHI concentration measure sum(w_i^2)
    estimated_turnover: float      # 0.5 * sum(|w_i - w_current|)
    allocations: List[AssetAllocation]
    sector_allocations: Dict[str, float]
    constraints_applied: PortfolioConstraints
    alternatives_comparison: List[AlternativeOptimizationSummary]
    evidence_references: Dict[str, Any]
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "portfolio_id": self.portfolio_id,
            "as_of_date": self.as_of_date.isoformat(),
            "timestamp": self.timestamp.isoformat(),
            "objective": self.objective,
            "risk_free_rate": self.risk_free_rate,
            "benchmark_symbol": self.benchmark_symbol,
            "expected_annual_return": self.expected_annual_return,
            "expected_annual_volatility": self.expected_annual_volatility,
            "expected_sharpe_ratio": self.expected_sharpe_ratio,
            "effective_number_of_assets": self.effective_number_of_assets,
            "herfindahl_index": self.herfindahl_index,
            "estimated_turnover": self.estimated_turnover,
            "allocations": [a.to_dict() for a in self.allocations],
            "sector_allocations": self.sector_allocations,
            "constraints_applied": self.constraints_applied.to_dict(),
            "alternatives_comparison": [alt.to_dict() for alt in self.alternatives_comparison],
            "evidence_references": self.evidence_references,
            "warnings": self.warnings,
        }


@dataclass
class ConstituentRiskContribution:
    """Decomposition of portfolio risk contribution for an individual security."""
    symbol: str
    weight: float
    marginal_contribution_to_risk: float # MCR = (Sigma w)_i / sigma_p
    percentage_contribution_to_risk: float # PCR = w_i * MCR / sigma_p (%)
    trailing_1y_return: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PortfolioEvaluationReport:
    """
    Master Portfolio Evaluation Output Contract.
    Captures backward-looking historical audit, tail risk, and benchmark comparison.
    """
    portfolio_id: str
    as_of_date: date
    timestamp: datetime
    benchmark_symbol: str
    risk_free_rate: float
    observation_sessions: int      # Typically 252 trading sessions
    historical_annual_return: float # Realized arithmetic annualized return (%)
    cagr_annual_return: float      # Compound Annual Growth Rate (CAGR) (%)
    benchmark_annual_return: float  # Realized arithmetic benchmark return (%)
    benchmark_cagr_annual_return: float # Benchmark CAGR (%)
    excess_annual_return: float     # Portfolio Return - Benchmark Return (%)
    annualized_volatility: float   # Realized annualized volatility (%)
    benchmark_volatility: float
    beta_nifty50: float            # Systematic exposure to benchmark
    tracking_error: float          # Std dev of excess returns vs benchmark (%)
    information_ratio: float       # Excess Return / Tracking Error
    sharpe_ratio: float            # (Return - Rf) / Volatility
    sortino_ratio: float           # (Return - Rf) / Downside Deviation
    calmar_ratio: float            # Return / Max Drawdown
    max_drawdown: float            # Worst peak-to-trough historical drop (%)
    current_drawdown: float        # Current decline from peak (%)
    var_95_1d: float               # 1-day Value at Risk at 95% confidence (%)
    var_99_1d: float               # 1-day Value at Risk at 99% confidence (%)
    cvar_95_1d: float              # 1-day Expected Shortfall at 95% confidence (%)
    cvar_99_1d: float              # 1-day Expected Shortfall at 99% confidence (%)
    herfindahl_index: float        # Concentration measure
    effective_number_of_assets: float
    holdings: List[ConstituentRiskContribution]
    sector_exposures: Dict[str, float]
    top_contributors_to_return: List[Dict[str, Any]]
    top_contributors_to_risk: List[Dict[str, Any]]
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "portfolio_id": self.portfolio_id,
            "as_of_date": self.as_of_date.isoformat(),
            "timestamp": self.timestamp.isoformat(),
            "benchmark_symbol": self.benchmark_symbol,
            "risk_free_rate": self.risk_free_rate,
            "observation_sessions": self.observation_sessions,
            "historical_annual_return": self.historical_annual_return,
            "cagr_annual_return": self.cagr_annual_return,
            "benchmark_annual_return": self.benchmark_annual_return,
            "benchmark_cagr_annual_return": self.benchmark_cagr_annual_return,
            "excess_annual_return": self.excess_annual_return,
            "annualized_volatility": self.annualized_volatility,
            "benchmark_volatility": self.benchmark_volatility,
            "beta_nifty50": self.beta_nifty50,
            "tracking_error": self.tracking_error,
            "information_ratio": self.information_ratio,
            "sharpe_ratio": self.sharpe_ratio,
            "sortino_ratio": self.sortino_ratio,
            "calmar_ratio": self.calmar_ratio,
            "max_drawdown": self.max_drawdown,
            "current_drawdown": self.current_drawdown,
            "var_95_1d": self.var_95_1d,
            "var_99_1d": self.var_99_1d,
            "cvar_95_1d": self.cvar_95_1d,
            "cvar_99_1d": self.cvar_99_1d,
            "herfindahl_index": self.herfindahl_index,
            "effective_number_of_assets": self.effective_number_of_assets,
            "holdings": [h.to_dict() for h in self.holdings],
            "sector_exposures": self.sector_exposures,
            "top_contributors_to_return": self.top_contributors_to_return,
            "top_contributors_to_risk": self.top_contributors_to_risk,
            "warnings": self.warnings,
        }
