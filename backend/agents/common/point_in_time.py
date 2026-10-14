"""
Point-in-time (PIT) helpers.

Every query that feeds an analysis for a historical `as_of_date` must only see
data that was publicly known on that date. Prices are known at their candle
date. Financial statements are known when they are filed, which in India is
up to 45 days after a quarter end and 60 days after the fiscal year end
(SEBI LODR Regulation 33).

FinEdge currently stores `result_date == period_end`, so the filing date is
unknown. When `result_date` is missing or not after `period_end`, we assume
the statutory maximum lag, which is the conservative choice: it can hide data
that was available slightly earlier, but it can never leak future data.
"""

from datetime import date, timedelta
from typing import Optional

ANNUAL_FILING_LAG_DAYS = 60
QUARTERLY_FILING_LAG_DAYS = 45


def filing_lag_days(period_type: str) -> int:
    return ANNUAL_FILING_LAG_DAYS if (period_type or "").lower() == "annual" else QUARTERLY_FILING_LAG_DAYS


def availability_date(period_end: date, result_date: Optional[date], period_type: str) -> date:
    """Date on which a financial statement for `period_end` became public."""
    if result_date is not None and result_date > period_end:
        return result_date
    return period_end + timedelta(days=filing_lag_days(period_type))


def financials_available_sql(period_end_col: str = "period_end", alias: str = "") -> str:
    """
    SQL boolean expression that is true when a statement row was public on the
    date bound to a single `%s` placeholder. Columns `result_date` and
    `period_type` must exist on the same table.
    """
    p = f"{alias}." if alias else ""
    return (
        f"(CASE WHEN {p}result_date IS NOT NULL AND {p}result_date > {p}{period_end_col} "
        f"THEN {p}result_date "
        f"ELSE {p}{period_end_col} + (CASE WHEN {p}period_type = 'annual' "
        f"THEN {ANNUAL_FILING_LAG_DAYS} ELSE {QUARTERLY_FILING_LAG_DAYS} END) END) <= %s"
    )


def effective_as_of(as_of_date: Optional[date]) -> date:
    """`as_of_date` or today when the caller wants the live view."""
    return as_of_date or date.today()
