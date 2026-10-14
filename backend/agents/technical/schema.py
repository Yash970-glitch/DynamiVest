"""
Technical Analysis Agent - Data Schema & Types

Defines strict structured output types for all technical analysis components:
- Security Information
- Technical State
- Deterministic Indicator Evidence
- Pattern / Relationship Model
- Probabilistic Price Path Forecast (statistical baseline)
- Market Structure & Support / Resistance
- Technical Synthesis & Conflict Analysis
- Frontend Chartable Data Payload
"""

from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from typing import Any, Dict, List, Optional


@dataclass
class SecurityInfo:
    symbol: str
    company_name: str
    company_id: int
    analysis_timestamp: datetime
    data_start_date: date
    data_end_date: date
    last_close_price: float
    timeframe: str = "1d"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["analysis_timestamp"] = self.analysis_timestamp.isoformat()
        d["data_start_date"] = self.data_start_date.isoformat()
        d["data_end_date"] = self.data_end_date.isoformat()
        return d


@dataclass
class TechnicalState:
    trend_state: str  # Strong Uptrend, Weak Uptrend, Rangebound, Weak Downtrend, Strong Downtrend
    market_structure: str  # Higher Highs & Higher Lows, Lower Highs & Lower Lows, Consolidation, Transition
    momentum_regime: str  # Strong Bullish, Bullish Divergence, Neutral, Bearish Divergence, Strong Bearish
    volatility_regime: str  # Low / Contracting, Normal, High / Expanding, Extreme
    volume_state: str  # High Accumulation, Normal Volume, Low Activity, Volume Climax / Distribution
    drawdown_state: str  # Near Peak (0-5%), Moderate Drawdown (5-15%), Deep Drawdown (15-30%), Severe Drawdown (>30%)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class IndicatorEvidence:
    # Trend & EMA Alignment
    price_vs_ema20: Optional[float] = None
    price_vs_ema50: Optional[float] = None
    price_vs_ema200: Optional[float] = None
    ema20_vs_ema50: Optional[float] = None
    ema50_vs_ema200: Optional[float] = None
    ema_stack_order: str = "Mixed"  # Bullish Alignment (P > EMA20 > EMA50 > EMA200), Bearish Alignment, Mixed

    # Returns
    return_5d: Optional[float] = None
    return_20d: Optional[float] = None
    return_60d: Optional[float] = None

    # Momentum
    rsi_14: Optional[float] = None
    rsi_state: str = "Neutral"  # Overbought (>70), Bullish (55-70), Neutral (45-55), Bearish (30-45), Oversold (<30)
    macd_histogram: Optional[float] = None
    macd_regime: str = "Neutral"  # Expanding Bullish, Contracting Bullish, Expanding Bearish, Contracting Bearish

    # Volatility & Drawdown
    atr_pct: Optional[float] = None
    volatility_20d: Optional[float] = None
    drawdown_252d: Optional[float] = None

    # Volume
    volume_ratio_20d: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class HistoricalPatternMatch:
    historical_date: str
    similarity_score: float  # 0.0 to 1.0
    subsequent_5d_return: float
    subsequent_20d_return: float
    subsequent_60d_return: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PatternRelationshipAnalysis:
    detected_configuration: str
    probability_upward_20d: float  # e.g., 0.65
    probability_downward_20d: float  # e.g., 0.35
    expected_return_20d: float  # Mean forward return of similar historical configurations
    median_return_20d: float
    return_standard_deviation_20d: float
    historical_match_count: int
    top_historical_matches: List[HistoricalPatternMatch] = field(default_factory=list)
    confidence: float = 0.0  # 0.0 to 1.0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["top_historical_matches"] = [m.to_dict() if isinstance(m, HistoricalPatternMatch) else m for m in self.top_historical_matches]
        return d


@dataclass
class ForecastPathPoint:
    step: int
    forecast_date: str
    predicted_close: float
    lower_bound_10th: float
    median_bound_50th: float
    upper_bound_90th: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PriceForecast:
    model_version: str = "gbm-baseline-v1"
    forecast_horizon_days: int = 21
    current_price: float = 0.0
    projected_price_terminal: float = 0.0
    expected_forward_return_pct: float = 0.0
    lower_bound_terminal_10th: float = 0.0
    upper_bound_terminal_90th: float = 0.0
    uncertainty_score: float = 0.0  # Normalized dispersion score (0.0 to 1.0)
    forecast_path: List[ForecastPathPoint] = field(default_factory=list)
    sample_paths_count: int = 20
    methodology: str = ""
    is_heuristic: bool = True  # True unless the model was validated out-of-sample
    skill_assessment: str = ""  # Plain-language summary of out-of-sample skill
    validation: Dict[str, Any] = field(default_factory=dict)  # Holdout metrics vs baselines
    baseline_comparison: Dict[str, Any] = field(default_factory=dict)  # GBM baseline for the same date
    feature_contributions: Dict[str, float] = field(default_factory=dict)  # % log-return per feature

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["forecast_path"] = [p.to_dict() if isinstance(p, ForecastPathPoint) else p for p in self.forecast_path]
        return d


@dataclass
class PriceLevelZone:
    level_type: str  # Major Support, Minor Support, Major Resistance, Minor Resistance
    price_low: float
    price_high: float
    significance_score: float  # Strength of historical reaction/touches
    description: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SupportResistanceAnalysis:
    support_zones: List[PriceLevelZone] = field(default_factory=list)
    resistance_zones: List[PriceLevelZone] = field(default_factory=list)
    nearest_support: Optional[float] = None
    nearest_resistance: Optional[float] = None
    distance_to_nearest_support_pct: Optional[float] = None
    distance_to_nearest_resistance_pct: Optional[float] = None
    key_swing_high: Optional[float] = None
    key_swing_low: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["support_zones"] = [z.to_dict() if isinstance(z, PriceLevelZone) else z for z in self.support_zones]
        d["resistance_zones"] = [z.to_dict() if isinstance(z, PriceLevelZone) else z for z in self.resistance_zones]
        return d


@dataclass
class TechnicalSynthesis:
    headline_condition: str
    supporting_evidence: List[str] = field(default_factory=list)
    conflicting_evidence: List[str] = field(default_factory=list)
    expected_future_behavior: str = ""
    key_technical_risks: List[str] = field(default_factory=list)
    uncertainty_assessment: str = ""
    overall_technical_bias: str = "Neutral / Mixed"  # Strongly Bullish, Moderately Bullish, Neutral / Mixed, Moderately Bearish, Strongly Bearish
    evidence_consistency_score: float = 0.5  # 0.0 to 1.0 (how well indicators, pattern model, and price forecast agree)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ChartDataSeries:
    """Machine-readable series for frontend chart rendering (Lightweight Charts / TradingView)."""
    dates: List[str] = field(default_factory=list)
    open_prices: List[float] = field(default_factory=list)
    high_prices: List[float] = field(default_factory=list)
    low_prices: List[float] = field(default_factory=list)
    close_prices: List[float] = field(default_factory=list)
    volumes: List[float] = field(default_factory=list)
    ema20: List[Optional[float]] = field(default_factory=list)
    ema50: List[Optional[float]] = field(default_factory=list)
    ema200: List[Optional[float]] = field(default_factory=list)
    forecast_dates: List[str] = field(default_factory=list)
    forecast_path: List[float] = field(default_factory=list)
    forecast_lower_band: List[float] = field(default_factory=list)
    forecast_upper_band: List[float] = field(default_factory=list)
    support_lines: List[float] = field(default_factory=list)
    resistance_lines: List[float] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TechnicalAnalysisReport:
    """
    Master unified Technical Analysis Report produced by the Technical Agent.
    Strictly non-decision: provides quantitative technical evidence, probabilistic paths,
    and market structure without final buy/sell recommendations.
    """
    security_info: SecurityInfo
    technical_state: TechnicalState
    indicator_evidence: IndicatorEvidence
    market_structure: SupportResistanceAnalysis
    pattern_relationship: PatternRelationshipAnalysis
    price_forecast: PriceForecast
    synthesis: TechnicalSynthesis
    chart_data: ChartDataSeries

    def to_dict(self) -> Dict[str, Any]:
        return {
            "security_info": self.security_info.to_dict(),
            "technical_state": self.technical_state.to_dict(),
            "indicator_evidence": self.indicator_evidence.to_dict(),
            "market_structure": self.market_structure.to_dict(),
            "pattern_relationship": self.pattern_relationship.to_dict(),
            "price_forecast": self.price_forecast.to_dict(),
            "synthesis": self.synthesis.to_dict(),
            "chart_data": self.chart_data.to_dict(),
        }
