"""
News Intelligence & Catalyst Agent - Schemas & Data Models

Defines strongly-typed data structures for:
- Normalized News Articles
- Clustered News Events & Catalyst Tracking
- Company News & Catalyst State
- Macro / Broad Market News State
- News Intelligence Synthesis Report for Reasoning Agent
"""

from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from typing import Any, Dict, List, Optional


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
    """Clustered financial catalyst event for event-study and reasoning."""
    headline: str
    event_category: str  # 'Corporate', 'Macro', 'Sector', 'Market'
    catalyst_type: str   # 'earnings_beat', 'order_win', 'regulatory_action', 'crude_shock', etc.
    entity_sentiment_score: float  # -1.0 to +1.0
    importance_score: int  # 0 to 100
    expected_impact: str   # 'Positive', 'Negative', 'Neutral', 'Volatile'
    expected_horizon: str  # '1-5D', '1-4W', '1-3M'
    narrative_summary: str = ""
    transmission_mechanism: str = ""
    impacted_sectors: List[str] = field(default_factory=list)
    impacted_asset_classes: List[str] = field(default_factory=list)
    severity_level: str = "Moderate Catalyst"  # 'Critical / Systemic', 'Major Sector Shock', 'Moderate Catalyst', 'Low / Noise'
    second_order_implications: str = ""
    event_id: Optional[int] = None
    article_uuid: Optional[str] = None
    company_id: Optional[int] = None
    symbol: Optional[str] = None
    sector_id: Optional[int] = None
    observed_return_1d: Optional[float] = None
    observed_return_5d: Optional[float] = None
    observed_return_20d: Optional[float] = None
    published_at: Optional[datetime] = None
    url: Optional[str] = None
    source_name: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if self.published_at:
            d["published_at"] = self.published_at.isoformat()
        return d


@dataclass
class CompanyNewsState:
    """Aggregated qualitative news and catalyst state for an individual equity."""
    symbol: str
    company_id: Optional[int]
    company_name: str
    article_count: int
    average_sentiment: float  # -1.0 to +1.0
    sentiment_label: str      # 'Strongly Bullish', 'Mildly Bullish', 'Neutral', 'Mildly Bearish', 'Strongly Bearish'
    sentiment_dispersion: float
    catalyst_events: List[NewsEvent] = field(default_factory=list)
    top_headlines: List[str] = field(default_factory=list)
    catalyst_summary: str = ""
    fetch_suppressed: bool = False
    trigger_reason: str = ""
    recent_price_move_1d: Optional[float] = None
    recent_price_move_3d: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "company_id": self.company_id,
            "company_name": self.company_name,
            "article_count": self.article_count,
            "average_sentiment": round(self.average_sentiment, 4),
            "sentiment_label": self.sentiment_label,
            "sentiment_dispersion": round(self.sentiment_dispersion, 4),
            "catalyst_events": [ev.to_dict() for ev in self.catalyst_events],
            "top_headlines": self.top_headlines,
            "catalyst_summary": self.catalyst_summary,
            "fetch_suppressed": self.fetch_suppressed,
            "trigger_reason": self.trigger_reason,
            "recent_price_move_1d": round(self.recent_price_move_1d, 4) if self.recent_price_move_1d is not None else None,
            "recent_price_move_3d": round(self.recent_price_move_3d, 4) if self.recent_price_move_3d is not None else None,
        }


@dataclass
class MarketNewsState:
    """Macro and broad Indian equity news sentiment state."""
    macro_theme: str
    overall_market_sentiment: float
    sentiment_label: str
    active_macro_catalysts: List[NewsEvent] = field(default_factory=list)
    crude_oil_sentiment: Optional[float] = None
    currency_sentiment: Optional[float] = None
    interest_rate_sentiment: Optional[float] = None
    market_headlines: List[str] = field(default_factory=list)
    synthesis_summary: str = ""
    transmission_analysis: str = ""
    systemic_risk_level: str = "Moderate"
    sector_vulnerability_matrix: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "macro_theme": self.macro_theme,
            "overall_market_sentiment": round(self.overall_market_sentiment, 4),
            "sentiment_label": self.sentiment_label,
            "active_macro_catalysts": [ev.to_dict() for ev in self.active_macro_catalysts],
            "crude_oil_sentiment": round(self.crude_oil_sentiment, 4) if self.crude_oil_sentiment is not None else None,
            "currency_sentiment": round(self.currency_sentiment, 4) if self.currency_sentiment is not None else None,
            "interest_rate_sentiment": round(self.interest_rate_sentiment, 4) if self.interest_rate_sentiment is not None else None,
            "market_headlines": self.market_headlines,
            "synthesis_summary": self.synthesis_summary,
            "transmission_analysis": self.transmission_analysis,
            "systemic_risk_level": self.systemic_risk_level,
            "sector_vulnerability_matrix": self.sector_vulnerability_matrix,
        }


@dataclass
class NewsIntelligenceReport:
    """Master Qualitative News Intelligence Report delivered to the Reasoning Agent."""
    as_of_date: date
    market_news_state: Optional[MarketNewsState] = None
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
