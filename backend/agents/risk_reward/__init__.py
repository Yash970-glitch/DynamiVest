"""
Risk & Reward Agent Package
"""

from backend.agents.risk_reward.schema import (
    RiskRewardReport,
    HistoricalRiskMetrics,
    RiskProfileBreakdown,
    RequiredReturnHurdle,
    MultiHorizonExpectedReturn,
    AlphaAssessment,
    RiskAdjustedMetrics,
    ReturnScenarios,
    SignalAlignmentSummary,
    OpportunityAlternative,
)
from backend.agents.risk_reward.agent import RiskRewardAgent
from backend.agents.risk_reward.service import RiskRewardService

__all__ = [
    "RiskRewardAgent",
    "RiskRewardService",
    "RiskRewardReport",
    "HistoricalRiskMetrics",
    "RiskProfileBreakdown",
    "RequiredReturnHurdle",
    "MultiHorizonExpectedReturn",
    "AlphaAssessment",
    "RiskAdjustedMetrics",
    "ReturnScenarios",
    "SignalAlignmentSummary",
    "OpportunityAlternative",
]
