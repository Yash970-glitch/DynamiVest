"""
Market Sentiment & Intelligence Agent - Data Schemas & Models

Defines strict typed dataclasses for:
- Market Regime Classification, Evidence Breakdown & State Transitions
- Cross-Asset Spillover Dynamics & Directional Transmission (Equities, Commodities, FX)
- Sector Rotation Framework (RRG Quadrants, Rank Migration & Leadership Lifecycle)
- Forward Sector Bias & Historical Outperformance Win Rates (5D, 20D, 60D)
- Multi-Asset Historical Analogues & Realized Trajectories
- Strategic Market Intelligence Synthesis for Reasoning Agent
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from typing import Any, Dict, List, Optional


@dataclass
class MarketRegimeState:
    """Quantitative Market Regime Classification, Evidence Breakdown & Transition Dynamics."""
    regime_name: str  # 'Bullish Expansion', 'Bullish Consolidation / Rotational', 'Volatile Pullback', 'Systemic Risk-Off'
    trend_score: float  # 0 to 100 (Benchmark moving average alignment & slope)
    breadth_score: float  # 0 to 100 (% of sectors participating above 50 EMA & positive 20D)
    volatility_score: float  # 0 to 100 (100 = Calm/Subdued VIX, 0 = High Volatility Panic)
    macro_stress_score: float  # 0 to 100 (Currency depreciation velocity + Crude spikes)
    overall_market_health: float  # 0 to 100 (Composite quantitative health score)
    regime_confidence: float  # 0.0 to 1.0
    transition_probabilities: Dict[str, float] = field(default_factory=dict)
    evidence_breakdown: Dict[str, Any] = field(default_factory=dict)
    regime_characteristics_summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CrossAssetSpillover:
    """Directional Cross-Asset Relationship & Shock Transmission Metric."""
    asset_pair: str  # e.g., 'CRUDEOIL -> NIFAUT'
    driver_asset: str  # Macro Driver (Crude, USD/INR, Gold, Copper, Silver)
    target_asset: str  # Equity Sector or Benchmark
    correlation_20d: float
    correlation_60d: float
    correlation_120d: float
    correlation_252d: float
    correlation_status: str  # 'Strengthening Negative', 'Strengthening Positive', 'Decoupled', 'Stable Negative', 'Stable Positive'
    relationship_strength: str  # 'Negligible', 'Weak', 'Moderate', 'Strong', 'Very Strong'
    is_statistically_significant: bool  # True if p < 0.05 (|t| >= 2.10)
    is_relationship_reversal: bool  # True if 20D sign inverted vs 252D baseline
    optimal_lag_days: int  # Driver strictly leads target by N days (1 to 20)
    lead_lag_summary: str  # e.g., 'Crude leads Auto by 5 days'
    transmission_role: str  # 'Shock Transmitter', 'Shock Receiver', 'Neutral'
    economic_rationale: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SectorRotationQuadrant:
    """Sector Positioning within Relative Rotation Framework (RRG)."""
    sector_symbol: str
    sector_name: str
    relative_strength_ratio: float  # Normalized RS vs NIFTY 500 (100 = parity)
    momentum_acceleration: float  # Velocity of relative strength change
    quadrant: str  # 'Leading', 'Emerging (Improving)', 'Weakening', 'Lagging'
    category: str  # 'Current Leader', 'Emerging Leader', 'Weakening Leader', 'Laggard'
    leadership_score: float  # 0.0 to 100.0
    current_rank: int
    previous_rank: int
    rank_change: int  # Positive = rising in rank over 20-day window
    lifecycle_stage_summary: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SectorForwardBias:
    """Forward Sector Outperformance Bias & Empirical Win Rates vs NIFTY 500."""
    sector_symbol: str
    sector_name: str
    horizon_days: int  # 5, 20, 60
    category: str  # 'Current Leader', 'Emerging Leader', 'Weakening Leader', 'Laggard'
    relative_momentum_score: float  # 0.0 to 100.0 (Quantitative multi-factor score)
    historical_win_rate_pct: float  # Empirical historical outperformance frequency in similar quadrant/regime
    expected_excess_return_pct: float  # Calibrated excess return vs NIFTY 500
    confidence_level: str  # 'High', 'Medium', 'Low'
    key_drivers: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# Backwards compatibility alias
SectorOutperformanceProbability = SectorForwardBias


@dataclass
class HistoricalMarketAnalogue:
    """Historical Multi-Asset State Pattern Match & Realized Subsequent Trajectory."""
    match_rank: int
    historical_date: str  # YYYY-MM-DD
    similarity_pct: float  # Calibrated similarity % (0% to 100%)
    historical_context_summary: str
    subsequent_market_return_5d: Optional[float]
    subsequent_market_return_20d: Optional[float]
    subsequent_market_return_60d: Optional[float]
    top_outperforming_sectors_20d: List[str] = field(default_factory=list)
    key_historical_takeaway: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExecutiveMarketSynthesis:
    """Strategic Market Intelligence Synthesis for Downstream Reasoning Agent."""
    headline_verdict: str
    primary_regime_bias: str  # 'Risk-On Aggressive', 'Selective Sector Rotation', 'Orderly Pullback / Buy Dips', 'Capital Preservation'
    market_trend_assessment: str
    market_breadth_evaluation: str
    macro_transmission_summary: str
    current_leaders: List[str] = field(default_factory=list)
    emerging_leaders: List[str] = field(default_factory=list)
    vulnerable_sectors: List[str] = field(default_factory=list)
    key_cross_asset_watchpoints: List[str] = field(default_factory=list)
    regime_invalidation_triggers: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MarketSentimentReport:
    """
    Unified Master Market Intelligence & Sentiment Report.
    Strictly non-decision: produces quantitative macro evidence, sector rotation rankings,
    cross-asset spillovers, and historical analogue paths for the Reasoning Agent.
    """
    analysis_date: date
    market_regime: MarketRegimeState
    cross_asset_spillovers: List[CrossAssetSpillover]
    sector_rotation: List[SectorRotationQuadrant]
    sector_forward_bias_20d: List[SectorForwardBias]
    historical_analogues: List[HistoricalMarketAnalogue]
    synthesis: ExecutiveMarketSynthesis
    system_connectedness_pct: float = 0.0  # Diebold-Yilmaz Total System Spillover Connectedness %
    net_shock_transmitters: List[str] = field(default_factory=list)
    net_shock_receivers: List[str] = field(default_factory=list)
    data_quality_notes: List[str] = field(default_factory=list)
    analysis_timestamp: datetime = field(default_factory=datetime.now)

    @property
    def sector_predictions_20d(self) -> List[SectorForwardBias]:
        """Backwards compatibility alias."""
        return self.sector_forward_bias_20d

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis_date": self.analysis_date.isoformat(),
            "market_regime": self.market_regime.to_dict(),
            "cross_asset_spillovers": [s.to_dict() for s in self.cross_asset_spillovers],
            "sector_rotation": [r.to_dict() for r in self.sector_rotation],
            "sector_forward_bias_20d": [p.to_dict() for p in self.sector_forward_bias_20d],
            "historical_analogues": [a.to_dict() for a in self.historical_analogues],
            "synthesis": self.synthesis.to_dict(),
            "system_connectedness_pct": round(self.system_connectedness_pct, 1),
            "net_shock_transmitters": self.net_shock_transmitters,
            "net_shock_receivers": self.net_shock_receivers,
            "data_quality_notes": self.data_quality_notes,
            "analysis_timestamp": self.analysis_timestamp.isoformat(),
        }
