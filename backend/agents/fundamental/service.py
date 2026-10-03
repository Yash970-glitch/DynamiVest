"""
Fundamental Agent Service

Public API gateway for the Reasoning Agent, Risk Agent, Portfolio Optimization System,
and API layer to execute deep fundamental and forensic analysis for any listed company.
"""

from typing import Dict, Any, Optional
from backend.agents.fundamental.agent import FundamentalAnalysisAgent
from backend.agents.fundamental.schema import FundamentalAnalysisReport


class FundamentalAgentService:
    """
    Service gateway for the Fundamental Analysis Agent.
    """

    def __init__(self, connection=None):
        self.agent = FundamentalAnalysisAgent(connection=connection)

    def analyze_company(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Execute fundamental analysis and return structured dictionary payload.
        """
        report = self.agent.analyze(symbol=symbol)
        if not report:
            return None
        return report.to_dict()

    def analyze_company_report(self, symbol: str) -> Optional[FundamentalAnalysisReport]:
        """
        Execute fundamental analysis and return strongly-typed FundamentalAnalysisReport dataclass.
        """
        return self.agent.analyze(symbol=symbol)

    def close(self):
        self.agent.close()
