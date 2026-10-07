"""
DynamiVest News Intelligence & Catalyst Agent Package
"""

from backend.agents.news.schema import (
    EntityImpact,
    HistoricalReaction,
    NewsArticle,
    NewsEvent,
    CompanyNewsState,
    MacroNewsImpactState,
    MarketNewsState,
    NewsIntelligenceReport,
)
from backend.agents.news.entity_resolver import EntityResolver
from backend.agents.news.catalyst_engine import CatalystEngine
from backend.agents.news.event_study import EventStudyEngine
from backend.agents.news.agent import NewsIntelligenceAgent
from backend.agents.news.service import NewsIntelligenceService

__all__ = [
    "EntityImpact",
    "HistoricalReaction",
    "NewsArticle",
    "NewsEvent",
    "CompanyNewsState",
    "MacroNewsImpactState",
    "MarketNewsState",
    "NewsIntelligenceReport",
    "EntityResolver",
    "CatalystEngine",
    "EventStudyEngine",
    "NewsIntelligenceAgent",
    "NewsIntelligenceService",
]
