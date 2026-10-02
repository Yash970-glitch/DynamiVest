"""
Technical Agent Service

Provides public query APIs for the Reasoning Agent, Risk Agent, Portfolio Optimization System,
and FastAPI backend to execute technical analysis on single stocks or lists of securities.
"""

from typing import Dict, Any, List, Optional
from backend.agents.technical.agent import TechnicalAnalysisAgent
from backend.agents.technical.schema import TechnicalAnalysisReport


class TechnicalAgentService:
    """
    Service gateway for the Technical Analysis Agent.
    """

    def __init__(self, connection=None):
        self.agent = TechnicalAnalysisAgent(connection=connection)

    def analyze_security(
        self,
        symbol: str,
        timeframe: str = "1d",
        forecast_horizon_days: int = 21,
    ) -> Optional[Dict[str, Any]]:
        """
        Run technical analysis for a symbol and return structured dictionary.
        """
        report = self.agent.analyze(
            symbol=symbol,
            timeframe=timeframe,
            forecast_horizon_days=forecast_horizon_days,
        )
        if not report:
            return None
        return report.to_dict()

    def analyze_security_report(
        self,
        symbol: str,
        timeframe: str = "1d",
        forecast_horizon_days: int = 21,
    ) -> Optional[TechnicalAnalysisReport]:
        """
        Run technical analysis for a symbol and return strongly-typed TechnicalAnalysisReport dataclass.
        """
        return self.agent.analyze(
            symbol=symbol,
            timeframe=timeframe,
            forecast_horizon_days=forecast_horizon_days,
        )

    def close(self):
        self.agent.close()
