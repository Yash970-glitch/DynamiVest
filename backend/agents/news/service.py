"""
News Intelligence Agent Service Gateway

Public API gateway for the Reasoning Agent, Risk Agent, and API layer
to retrieve qualitative news sentiment, catalyst classifications, and
macro intelligence.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from backend.agents.news.agent import NewsIntelligenceAgent
from backend.agents.news.schema import (
    CompanyNewsState,
    MarketNewsState,
    NewsIntelligenceReport,
)


class NewsIntelligenceService:
    """
    Public Service gateway for News Intelligence & Catalyst Agent.
    """

    def __init__(self, agent: Optional[NewsIntelligenceAgent] = None):
        self.agent = agent or NewsIntelligenceAgent()

    def get_news_intelligence_report(
        self,
        symbols: Optional[List[str]] = None,
        force_refresh: bool = False,
    ) -> NewsIntelligenceReport:
        """
        Execute full news evaluation and return strongly-typed NewsIntelligenceReport.
        """
        return self.agent.run_analysis(symbols=symbols, force_refresh=force_refresh)

    def get_news_intelligence_dict(
        self,
        symbols: Optional[List[str]] = None,
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        """
        Execute full news evaluation and return structured JSON dictionary.
        """
        report = self.get_news_intelligence_report(symbols=symbols, force_refresh=force_refresh)
        return report.to_dict()

    def get_company_news(
        self,
        symbol: str,
        force_refresh: bool = False,
        force_fetch: bool = False,
        as_of_date: Optional[date] = None,
    ) -> CompanyNewsState:
        """
        Retrieve news intelligence for an individual equity.
        If force_fetch is False, queries are conditionally triggered only on large price moves (|ΔP| >= 2.5%).
        With a past as_of_date, only stored articles published by that date are used.
        """
        try:
            return self.agent.get_company_hub_state(symbol, as_of_date=as_of_date, refresh=True)
        except Exception as ex:
            # Fall back to the legacy Marketaux path if the news hub is unavailable
            import logging
            logging.getLogger(__name__).warning("News hub failed for %s, using legacy path: %s", symbol, ex)
            return self.agent.get_company_news_state(
                symbol, force_refresh=force_refresh, force_fetch=force_fetch, as_of_date=as_of_date
            )

    def get_market_news(self, force_refresh: bool = False) -> MarketNewsState:
        """
        Retrieve macro and broad market news state.
        """
        return self.agent.get_market_news_state(force_refresh=force_refresh)

    def get_quota_status(self) -> Dict[str, Any]:
        """
        Retrieve current API quota consumption status.
        """
        return self.agent.client.get_quota_status()
