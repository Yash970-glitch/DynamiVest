"""
Risk & Reward Agent - Schema Definitions

Provides strongly typed data structures for quantitative risk metrics,
CAPM required return hurdles, multi-horizon expected returns, ex-ante alpha,
downside/tail risk measures (VaR/CVaR), return scenarios, signal divergence,
and peer opportunity comparisons.
"""

from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from typing import Dict, Any, List, Optional


@dataclass
class RiskFreeRateReference:
    """Benchmark risk-free rate reference data from official RBI G-Sec pipeline."""
    instrument: str = "GSEC"
    tenor: str = "10Y"
    rate_percent: float = 7.14  # e.g., 7.14%
    as_of_date: Optional[date] = None
    source: str = "RBI_WSS"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class HistoricalRiskMetrics:
    """Empirical historical volatility, systematic risk, and drawdown measures."""
    volatility_20d: float          # Annualized 20-day volatility (%)
    volatility_60d: float          # Annualized 60-day volatility (%)
    volatility_252d: float         # Annualized 1-year volatility (%)
    beta_nifty50: float            # Systematic risk vs NIFTY 50 benchmark
    beta_sector: Optional[float]   # Systematic risk vs sector benchmark index
    correlation_nifty50: float     # Correlation with NIFTY 50
    downside_beta: float = 1.0     # Downside beta vs benchmark on negative benchmark days
    beta_stability_ratio: float = 1.0  # downside_beta / beta_nifty50
    downside_deviation: float = 0.0      # Downside volatility relative to risk-free rate (%)
    max_drawdown: float = 0.0            # Maximum peak-to-trough decline (%)
    current_drawdown: float = 0.0        # Current decline from historical peak (%)
    var_95_1d: float = 0.0               # 1-day Value at Risk at 95% confidence (%)
    var_99_1d: float = 0.0               # 1-day Value at Risk at 99% confidence (%)
    var_95_5d: float = 0.0               # 5-day Value at Risk at 95% confidence (%)
    cvar_95_1d: float = 0.0              # 1-day Expected Shortfall / CVaR at 95% confidence (%)
    cvar_99_1d: float = 0.0              # 1-day Expected Shortfall / CVaR at 99% confidence (%)
    average_daily_volume: float = 0.0    # Average daily traded volume (shares)
    liquidity_proxy_tier: str = "High"      # 'High', 'Moderate', 'Low' based on turnover

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RiskProfileBreakdown:
    """Multi-factor decomposed risk score (0 to 100, where higher indicates greater risk)."""
    overall_risk_score: float      # Composite risk score (0 to 100)
    risk_tier: str                 # 'Low Risk', 'Moderate Risk', 'Elevated Risk', 'High Risk', 'Extreme Risk'
    market_risk_score: float       # Macro/Market regime exposure
    systematic_risk_score: float   # Beta-driven systematic sensitivity
    volatility_risk_score: float   # Volatility and variance level
    downside_risk_score: float     # Downside deviation & tail loss probability
    drawdown_risk_score: float     # Historical drawdown severity
    liquidity_risk_score: float    # Illiquidity & trading friction risk
    fundamental_risk_score: float  # Balance sheet leverage, interest coverage & solvency
    technical_risk_score: float    # Trend breakdown, overhead resistance & forecast uncertainty
    event_risk_score: float        # News catalyst shock risk
    weighting_method: str = "EVIDENCE_WEIGHTED_HEURISTIC"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RequiredReturnHurdle:
    """CAPM benchmark hurdle and evidence-adjusted required return rate."""
    risk_free_rate: float          # Benchmark 10Y G-Sec yield (Rf)
    market_equity_risk_premium: float  # Expected equity risk premium (Rm - Rf), default 5.5%
    beta: float
    capm_hurdle_rate: float        # Rf + Beta * ERP (%)
    adjusted_hurdle_rate: float    # CAPM hurdle + verified evidence premia (%)
    risk_premia_breakdown: List[Dict[str, Any]] = field(default_factory=list)
    erp_metadata: Dict[str, Any] = field(default_factory=dict)  # Audit metadata for ERP provenance

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExpectedReturnContribution:
    """Explainable return decomposition preventing double counting across specialist signals."""
    baseline_rf_rate: float
    fundamental_anchor_contribution: float
    technical_momentum_contribution: float
    market_regime_contribution: float
    news_catalyst_contribution: float
    risk_penalty_discount: float
    total_expected_return: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExpectedReturnHorizon:
    """Horizon-specific expected return estimate with explicit methodology and confidence."""
    horizon_label: str             # 'SHORT_TERM' (20D), 'MEDIUM_TERM' (60D), 'LONG_TERM' (12M)
    horizon_days: int              # 20, 60, 252
    expected_return_pct: float     # Annualized or nominal expected return (%)
    primary_anchor: str            # 'Statistical Baseline Forecast', 'Sector Rotation', 'Fundamental ROE/ROCE'
    confidence: float              # 0.0 to 1.0
    uncertainty_range_lower: float
    uncertainty_range_upper: float
    contributions: Optional[ExpectedReturnContribution] = None
    methodology: str = ""
    is_heuristic: bool = True      # Not validated out-of-sample; treat as indicative

    def to_dict(self) -> Dict[str, Any]:
        res = asdict(self)
        if self.contributions:
            res["contributions"] = self.contributions.to_dict()
        return res


@dataclass
class MultiHorizonExpectedReturn:
    """Multi-horizon expected return structure preserving distinct analytical methodologies."""
    short_term_20d: ExpectedReturnHorizon
    medium_term_60d: ExpectedReturnHorizon
    long_term_12m: ExpectedReturnHorizon

    def to_dict(self) -> Dict[str, Any]:
        return {
            "short_term_20d": self.short_term_20d.to_dict(),
            "medium_term_60d": self.medium_term_60d.to_dict(),
            "long_term_12m": self.long_term_12m.to_dict(),
        }


@dataclass
class AlphaAssessment:
    """Ex-ante expected alpha vs required hurdle and benchmark excess returns."""
    expected_alpha_capm_12m: float        # Long-term Expected Return - CAPM Hurdle (%)
    expected_alpha_short_term: float      # Short-term Expected Return - Prorated Hurdle (%)
    expected_excess_market_return: float  # Expected Return - Benchmark Return (%)
    expected_excess_sector_return: Optional[float] = None
    realized_alpha_1y: Optional[float] = None  # Historical 1-year Jensen's Alpha

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RiskAdjustedMetrics:
    """Standardized risk-adjusted efficiency ratios."""
    sharpe_ratio: float            # (E[R] - Rf) / Annualized Volatility
    sortino_ratio: float           # (E[R] - Rf) / Downside Deviation
    treynor_ratio: float           # (E[R] - Rf) / Beta
    calmar_ratio: float            # E[R] / Max Drawdown
    risk_reward_ratio: float       # Comprehensive Risk-Reward Score (> 1.0 is favorable)
    information_ratio: Optional[float] = None  # (E[R] - Rm) / Tracking Error
    omega_ratio: Optional[float] = None        # Gains over hurdle threshold / Losses below threshold

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ScenarioOutcome:
    """Specific scenario projection with probability and drivers."""
    probability: float             # 0.0 to 1.0 (probabilities sum to 1.0)
    expected_return_pct: float
    scenario_narrative: str
    key_drivers: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ReturnScenarios:
    """Bull, Base, and Bear scenario distributions."""
    horizon_label: str
    bull_scenario: ScenarioOutcome
    base_scenario: ScenarioOutcome
    bear_scenario: ScenarioOutcome
    weighted_expected_return: float
    probability_calibration_status: str  # 'CALIBRATED' or 'HEURISTIC'

    def to_dict(self) -> Dict[str, Any]:
        return {
            "horizon_label": self.horizon_label,
            "bull_scenario": self.bull_scenario.to_dict(),
            "base_scenario": self.base_scenario.to_dict(),
            "bear_scenario": self.bear_scenario.to_dict(),
            "weighted_expected_return": self.weighted_expected_return,
            "probability_calibration_status": self.probability_calibration_status,
        }


@dataclass
class SignalAlignmentSummary:
    """Audit of cross-agent signal agreement and explicit divergence detection."""
    fundamental_signal: str        # e.g. 'Strong Bullish', 'Neutral'
    technical_signal: str          # e.g. 'Bearish Pullback'
    news_signal: str               # e.g. 'Very Positive'
    market_regime_signal: str      # e.g. 'Bullish Expansion'
    alignment_level: str           # 'HIGH_CONVERGENCE', 'MODERATE_ALIGNMENT', 'SIGNIFICANT_DIVERGENCE'
    conflict_notes: List[str]
    synthesis_narrative: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class OpportunityAlternative:
    """Peer security comparison offering superior risk-adjusted profile."""
    symbol: str
    company_name: str
    sector_name: str
    comparison_type: str          # 'HIGHER_RETURN_SAME_RISK' or 'LOWER_RISK_SAME_RETURN'
    peer_expected_return_12m: float
    peer_beta: float
    peer_volatility: float
    peer_sortino: float
    comparative_advantage_narrative: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RiskRewardReport:
    """
    Master Risk & Reward Assessment Report.
    Produces comprehensive quantitative risk-return evaluation for downstream Reasoning Agent.
    Strictly excludes BUY/SELL/HOLD recommendations.
    """
    symbol: str
    company_name: str
    company_id: int
    sector_name: str
    assessment_timestamp: datetime
    data_as_of: date
    risk_free_rate_ref: RiskFreeRateReference
    risk_profile: RiskProfileBreakdown
    historical_risk: HistoricalRiskMetrics
    required_return: RequiredReturnHurdle
    expected_return: MultiHorizonExpectedReturn
    alpha_assessment: AlphaAssessment
    risk_adjusted_metrics: RiskAdjustedMetrics
    scenarios: ReturnScenarios
    signal_alignment: SignalAlignmentSummary
    standalone_attractiveness: str  # 'ATTRACTIVE', 'NEUTRAL', 'UNATTRACTIVE'
    superior_alternatives: List[OpportunityAlternative]
    confidence_score: float         # 0.00 to 1.00
    evidence_references: Dict[str, Any]
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "company_name": self.company_name,
            "company_id": self.company_id,
            "sector_name": self.sector_name,
            "assessment_timestamp": self.assessment_timestamp.isoformat(),
            "data_as_of": self.data_as_of.isoformat(),
            "risk_free_rate_ref": self.risk_free_rate_ref.to_dict(),
            "risk_profile": self.risk_profile.to_dict(),
            "historical_risk": self.historical_risk.to_dict(),
            "required_return": self.required_return.to_dict(),
            "expected_return": self.expected_return.to_dict(),
            "alpha_assessment": self.alpha_assessment.to_dict(),
            "risk_adjusted_metrics": self.risk_adjusted_metrics.to_dict(),
            "scenarios": self.scenarios.to_dict(),
            "signal_alignment": self.signal_alignment.to_dict(),
            "standalone_attractiveness": self.standalone_attractiveness,
            "superior_alternatives": [alt.to_dict() for alt in self.superior_alternatives],
            "confidence_score": self.confidence_score,
            "evidence_references": self.evidence_references,
            "warnings": self.warnings,
        }
