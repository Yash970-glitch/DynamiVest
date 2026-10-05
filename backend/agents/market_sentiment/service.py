"""
Market Sentiment Agent Service

Public API gateway for the Reasoning Agent, Risk Agent, Portfolio Optimization System,
and API layer to retrieve quantitative market regime, cross-asset spillovers, sector rotation,
and historical analogue intelligence.
"""

from datetime import date
from typing import Dict, Any, Optional
import pandas as pd

from backend.agents.market_sentiment.agent import MarketSentimentAgent
from backend.agents.market_sentiment.schema import MarketSentimentReport


class MarketSentimentService:
    """
    Service gateway for the Market Sentiment & Intelligence Agent.
    """

    def __init__(self):
        self.agent = MarketSentimentAgent()

    def get_market_sentiment_report(
        self,
        as_of_date: Optional[date] = None,
        prices_df: Optional[pd.DataFrame] = None,
    ) -> MarketSentimentReport:
        """
        Execute market intelligence evaluation and return strongly-typed MarketSentimentReport.
        """
        return self.agent.run_analysis(as_of_date=as_of_date, prices_df=prices_df)

    def get_market_sentiment_dict(
        self,
        as_of_date: Optional[date] = None,
        prices_df: Optional[pd.DataFrame] = None,
    ) -> Dict[str, Any]:
        """
        Execute market intelligence evaluation and return structured dictionary payload for API / JSON.
        """
        report = self.get_market_sentiment_report(as_of_date=as_of_date, prices_df=prices_df)
        return report.to_dict()
