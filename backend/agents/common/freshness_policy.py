"""
Freshness Policy Configuration

Defines configurable SLAs and staleness tolerances across datasets
to prevent unnecessary ETL provider calls when data is sufficiently fresh.
"""

from dataclasses import dataclass
from typing import Dict, Any


@dataclass(frozen=True)
class FreshnessRule:
    """Configurable freshness SLA rule for a specific dataset."""
    dataset: str
    max_staleness_calendar_days: int
    description: str


# Default declarative freshness policies (in calendar days, accounting for weekends & market holidays)
DEFAULT_FRESHNESS_POLICIES: Dict[str, FreshnessRule] = {
    "price_history": FreshnessRule(
        dataset="price_history",
        max_staleness_calendar_days=4,  # Tolerates 3-day holiday weekends without falsely flagging STALE
        description="Daily stock OHLCV candles (trading-day cadence)",
    ),
    "technical_features": FreshnessRule(
        dataset="technical_features",
        max_staleness_calendar_days=4,
        description="Technical indicators and Kronos price feature embeddings",
    ),
    "financial_statements": FreshnessRule(
        dataset="financial_statements",
        max_staleness_calendar_days=130,  # Quarterly reporting cadence (~90 days + 40 days filing window)
        description="Quarterly/Annual income statements, balance sheets, and cash flows",
    ),
    "fundamental_features": FreshnessRule(
        dataset="fundamental_features",
        max_staleness_calendar_days=130,
        description="Fundamental financial health ratios and metrics",
    ),
    "news": FreshnessRule(
        dataset="news",
        max_staleness_calendar_days=1,  # News freshness within 24 hours
        description="Marketaux news articles, sentiments, and catalysts",
    ),
    "market_index_features": FreshnessRule(
        dataset="market_index_features",
        max_staleness_calendar_days=4,
        description="Benchmark index metrics, market regime, and breadth",
    ),
    "risk_free_rates": FreshnessRule(
        dataset="risk_free_rates",
        max_staleness_calendar_days=15,  # Bi-weekly / holiday tolerance for central bank reporting
        description="Benchmark 10-Year Indian Government Security (G-Sec) par yield",
    ),
    "agent_analyses": FreshnessRule(
        dataset="agent_analyses",
        max_staleness_calendar_days=3,  # Cached specialist agent reports valid across a trading session
        description="Machine-readable specialist agent synthesis snapshot",
    ),
}


class FreshnessPolicy:
    """Policy engine determining whether a dataset is fresh or stale."""

    def __init__(self, policies: Dict[str, FreshnessRule] = None):
        self.policies = policies or DEFAULT_FRESHNESS_POLICIES

    def get_max_staleness_days(self, dataset: str) -> int:
        """Returns the maximum allowable staleness in calendar days for a dataset."""
        rule = self.policies.get(dataset)
        if rule:
            return rule.max_staleness_calendar_days
        return 7  # Conservative default fallback

    def is_fresh(self, dataset: str, staleness_days: int) -> bool:
        """Evaluates whether the given staleness days is within the configured SLA."""
        max_allowed = self.get_max_staleness_days(dataset)
        return staleness_days <= max_allowed
