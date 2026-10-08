"""
Risk & Reward Agent - Service Gateway

Provides public query APIs for the Reasoning Agent, Portfolio Optimizer,
and FastAPI backend to evaluate security-level risk-reward assessments.
"""

from typing import Dict, Any, Optional
from datetime import date

from backend.agents.risk_reward.agent import RiskRewardAgent
from backend.agents.risk_reward.schema import RiskRewardReport


class RiskRewardService:
    """Service gateway for the Risk & Reward Agent."""

    def __init__(self, connection=None, auto_orchestrate: bool = True):
        self.agent = RiskRewardAgent(connection=connection, auto_orchestrate=auto_orchestrate)

    def assess_security(
        self,
        symbol: str,
        as_of_date: Optional[date] = None,
        force_evidence_refresh: bool = False,
        auto_orchestrate: Optional[bool] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Runs Risk & Reward assessment for a given symbol and returns structured dictionary.
        """
        report = self.agent.analyze(
            symbol=symbol,
            as_of_date=as_of_date,
            force_evidence_refresh=force_evidence_refresh,
            auto_orchestrate=auto_orchestrate,
        )
        if not report:
            return None
        return report.to_dict()

    def assess_security_report(
        self,
        symbol: str,
        as_of_date: Optional[date] = None,
        force_evidence_refresh: bool = False,
        auto_orchestrate: Optional[bool] = None,
    ) -> Optional[RiskRewardReport]:
        """
        Runs Risk & Reward assessment for a given symbol and returns strongly-typed report object.
        """
        return self.agent.analyze(
            symbol=symbol,
            as_of_date=as_of_date,
            force_evidence_refresh=force_evidence_refresh,
            auto_orchestrate=auto_orchestrate,
        )

    def close(self):
        self.agent.close()
