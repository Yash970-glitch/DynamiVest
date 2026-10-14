"""
News Intelligence & Catalyst Agent - Schemas & Data Models

Core Responsibilities:
Analyze financial news and determine whether it is good or bad for the affected
company/sector/market, how strongly it affects them, why, and with what confidence.

Key Architectural Principles:
1. Strict separation of linguistic sentiment from financial economic impact.
2. Multi-entity asymmetric impact analysis (e.g., Crude shock hurts Auto/Paints but helps Oil Explorers).
3. Importance-weighted net impact scoring.
4. Objective catalyst reporting without claiming overall market regime, systemic risk, or buy/sell decisions.
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from typing import Any, Dict, List, Optional


@dataclass
class EntityImpact:
    """Explicit financial impact of a news event on a specific entity or sector."""
    entity_name: str           # e.g. 'Automobiles', 'RELIANCE', 'Indian Equities'
    entity_type: str           # 'company', 'sector', 'market'
    direction: str             # 'VERY_POSITIVE', 'POSITIVE', 'NEUTRAL', 'NEGATIVE', 'VERY_NEGATIVE', 'MIXED', 'UNCERTAIN'
    magnitude: int             # 0 to 100 (impact intensity)
    confidence: float          # 0.0 to 1.0
    time_horizon: str          # '1-5D', '1-4W', '1-3M'
    reason: str                # Clear economic rationale explaining why and how

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class HistoricalReaction:
    """Historical stock price reaction following this catalyst event."""
    status: str = "UNAVAILABLE"  # 'AVAILABLE' or 'UNAVAILABLE'
    return_1d: Optional[float] = None
    return_3d: Optional[float] = None
    return_5d: Optional[float] = None
    return_20d: Optional[float] = None
    relative_return_vs_nifty: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "return_1d": round(self.return_1d, 4) if self.return_1d is not None else None,
            "return_3d": round(self.return_3d, 4) if self.return_3d is not None else None,
            "return_5d": round(self.return_5d, 4) if self.return_5d is not None else None,
            "return_20d": round(self.return_20d, 4) if self.return_20d is not None else None,
            "relative_return_vs_nifty": round(self.relative_return_vs_nifty, 4) if self.relative_return_vs_nifty is not None else None,
        }


@dataclass
class NewsArticle:
    """Normalized representation of a financial news article."""
    uuid: str
    title: str
    description: Optional[str] = None
    snippet: Optional[str] = None
    url: Optional[str] = None
    source_name: Optional[str] = None
    published_at: Optional[datetime] = None
    symbols: List[str] = field(default_factory=list)
    sentiment_score: float = 0.0
    raw_payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if self.published_at:
            d["published_at"] = self.published_at.isoformat()
        return d


@dataclass
class NewsEvent:
    """Clustered financial catalyst event with explicit per-entity financial impact."""
    headline: str
    event_category: str            # 'Corporate', 'Macro', 'Sector', 'Market'
    catalyst_type: str             # 'earnings_beat', 'order_win', 'regulatory_action', 'crude_shock', etc.
    article_sentiment_score: float # -1.0 to +1.0 (linguistic tone from Marketaux)
    importance_score: int          # 0 to 100
    primary_impact: EntityImpact
    entity_impacts: List[EntityImpact] = field(default_factory=list)
    historical_reaction: HistoricalReaction = field(default_factory=HistoricalReaction)
    event_id: Optional[int] = None
    article_uuid: Optional[str] = None
    company_id: Optional[int] = None
    symbol: Optional[str] = None
    sector_id: Optional[int] = None
    published_at: Optional[datetime] = None
    url: Optional[str] = None
    source_name: Optional[str] = None

    # Backward compatibility properties
    @property
    def entity_sentiment_score(self) -> float:
        return self.article_sentiment_score

    @property
    def expected_impact(self) -> str:
        d = self.primary_impact.direction
        if "POSITIVE" in d:
            return "Positive"
        elif "NEGATIVE" in d:
            return "Negative"
        return "Neutral"

    @property
    def expected_horizon(self) -> str:
        return self.primary_impact.time_horizon

    @property
    def transmission_mechanism(self) -> str:
        return self.primary_impact.reason

    @property
    def impacted_sectors(self) -> List[str]:
        return [ei.entity_name for ei in self.entity_impacts if ei.entity_type == "sector"]

    @property
    def severity_level(self) -> str:
        if self.importance_score >= 80:
            return "Critical / Systemic Shock"
        elif self.importance_score >= 65:
            return "Major Sector Shock"
        elif self.importance_score >= 45:
            return "Moderate Catalyst"
        return "Low / Market Noise"

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "headline": self.headline,
            "event_category": self.event_category,
            "catalyst_type": self.catalyst_type,
            "article_sentiment_score": round(self.article_sentiment_score, 4),
            "importance_score": self.importance_score,
            "primary_impact": self.primary_impact.to_dict(),
            "entity_impacts": [ei.to_dict() for ei in self.entity_impacts],
            "historical_reaction": self.historical_reaction.to_dict(),
            "event_id": self.event_id,
            "article_uuid": self.article_uuid,
            "company_id": self.company_id,
            "symbol": self.symbol,
            "sector_id": self.sector_id,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "url": self.url,
            "source_name": self.source_name,
        }
        return d


@dataclass
class CompanyNewsState:
    """Aggregated qualitative financial impact state for an individual equity."""
    symbol: str
    company_id: Optional[int]
    company_name: str
    article_count: int
    average_article_sentiment: float      # -1.0 to +1.0
    net_financial_impact_score: float     # -100 to +100 (importance-weighted)
    dominant_direction: str               # 'VERY_POSITIVE', 'POSITIVE', 'NEUTRAL', 'NEGATIVE', 'VERY_NEGATIVE'
    confidence: float                     # 0.0 to 1.0
    catalyst_events: List[NewsEvent] = field(default_factory=list)
    top_headlines: List[str] = field(default_factory=list)
    impact_reasons: List[str] = field(default_factory=list)
    catalyst_summary: str = ""
    fetch_suppressed: bool = False
    trigger_reason: str = ""
    recent_price_move_1d: Optional[float] = None
    recent_price_move_3d: Optional[float] = None
    # Multi-source news hub outputs (all point-in-time)
    multi_source_sentiment: Dict[str, Any] = field(default_factory=dict)
    event_study: Dict[str, Any] = field(default_factory=dict)
    relative_behaviour: Dict[str, Any] = field(default_factory=dict)
    refresh_status: Dict[str, Any] = field(default_factory=dict)
    methodology: str = ""

    # Backward compatibility properties
    @property
    def average_sentiment(self) -> float:
        return self.average_article_sentiment

    @property
    def sentiment_label(self) -> str:
        d = self.dominant_direction
        if d == "VERY_POSITIVE":
            return "Strongly Bullish"
        elif d == "POSITIVE":
            return "Mildly Bullish"
        elif d == "VERY_NEGATIVE":
            return "Strongly Bearish"
        elif d == "NEGATIVE":
            return "Mildly Bearish"
        return "Neutral"

    @property
    def sentiment_dispersion(self) -> float:
        return 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "company_id": self.company_id,
            "company_name": self.company_name,
            "article_count": self.article_count,
            "average_article_sentiment": round(self.average_article_sentiment, 4),
            "net_financial_impact_score": round(self.net_financial_impact_score, 2),
            "dominant_direction": self.dominant_direction,
            "confidence": round(self.confidence, 4),
            "catalyst_events": [ev.to_dict() for ev in self.catalyst_events],
            "top_headlines": self.top_headlines,
            "impact_reasons": self.impact_reasons,
            "catalyst_summary": self.catalyst_summary,
            "fetch_suppressed": self.fetch_suppressed,
            "trigger_reason": self.trigger_reason,
            "recent_price_move_1d": round(self.recent_price_move_1d, 4) if self.recent_price_move_1d is not None else None,
            "recent_price_move_3d": round(self.recent_price_move_3d, 4) if self.recent_price_move_3d is not None else None,
            "multi_source_sentiment": self.multi_source_sentiment,
            "event_study": self.event_study,
            "relative_behaviour": self.relative_behaviour,
            "refresh_status": self.refresh_status,
            "methodology": self.methodology,
        }


@dataclass
class MacroNewsImpactState:
    """Aggregated financial news impact across broad market and sectors."""
    positive_catalysts_count: int
    negative_catalysts_count: int
    neutral_catalysts_count: int
    high_impact_positive_count: int
    high_impact_negative_count: int
    net_news_impact: float                                   # -100 to +100 (importance-weighted)
    dominant_direction: str                                  # 'POSITIVE', 'NEGATIVE', 'NEUTRAL', 'MIXED'
    confidence: float                                        # 0.0 to 1.0
    dominant_positive_catalysts: List[str] = field(default_factory=list)
    dominant_negative_catalysts: List[str] = field(default_factory=list)
    sector_impact_map: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    active_macro_catalysts: List[NewsEvent] = field(default_factory=list)
    impact_summary_narrative: str = ""

    # Backward compatibility properties
    @property
    def macro_theme(self) -> str:
        all_dom = self.dominant_negative_catalysts + self.dominant_positive_catalysts
        return " | ".join(all_dom[:2]) if all_dom else "Broad market news consolidation"

    @property
    def overall_market_sentiment(self) -> float:
        return self.net_news_impact / 100.0

    @property
    def sentiment_label(self) -> str:
        if self.net_news_impact >= 30:
            return "Strongly Bullish"
        elif self.net_news_impact >= 10:
            return "Mildly Bullish"
        elif self.net_news_impact <= -30:
            return "Strongly Bearish"
        elif self.net_news_impact <= -10:
            return "Mildly Bearish"
        return "Neutral"

    @property
    def transmission_analysis(self) -> str:
        return self.impact_summary_narrative

    @property
    def systemic_risk_level(self) -> str:
        return "N/A"

    @property
    def sector_vulnerability_matrix(self) -> Dict[str, str]:
        return {
            sec: f"{info.get('direction', 'NEUTRAL')} ({info.get('magnitude', 0)}/100): {info.get('reason', '')}"
            for sec, info in self.sector_impact_map.items()
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "positive_catalysts_count": self.positive_catalysts_count,
            "negative_catalysts_count": self.negative_catalysts_count,
            "neutral_catalysts_count": self.neutral_catalysts_count,
            "high_impact_positive_count": self.high_impact_positive_count,
            "high_impact_negative_count": self.high_impact_negative_count,
            "net_news_impact": round(self.net_news_impact, 2),
            "dominant_direction": self.dominant_direction,
            "confidence": round(self.confidence, 4),
            "dominant_positive_catalysts": self.dominant_positive_catalysts,
            "dominant_negative_catalysts": self.dominant_negative_catalysts,
            "sector_impact_map": self.sector_impact_map,
            "active_macro_catalysts": [ev.to_dict() for ev in self.active_macro_catalysts],
            "impact_summary_narrative": self.impact_summary_narrative,
        }


# Alias for backward compatibility
MarketNewsState = MacroNewsImpactState


@dataclass
class NewsIntelligenceReport:
    """Master Qualitative News Intelligence Report delivered to the Reasoning Agent."""
    as_of_date: date
    market_news_state: Optional[MacroNewsImpactState] = None
    company_states: Dict[str, CompanyNewsState] = field(default_factory=dict)
    all_recent_events: List[NewsEvent] = field(default_factory=list)
    quota_status: Dict[str, Any] = field(default_factory=dict)
    executive_summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "as_of_date": self.as_of_date.isoformat(),
            "market_news_state": self.market_news_state.to_dict() if self.market_news_state else None,
            "company_states": {k: v.to_dict() for k, v in self.company_states.items()},
            "all_recent_events": [ev.to_dict() for ev in self.all_recent_events],
            "quota_status": self.quota_status,
            "executive_summary": self.executive_summary,
        }
