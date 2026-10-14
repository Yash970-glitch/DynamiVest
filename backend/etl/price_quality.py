"""
Price quality pass.

FinEdge daily candles are mostly split-adjusted, but not always, and a few
symbols carry segments that belong to a different security. This pass finds
one-day breaks that no listed stock plausibly makes (a close below 0.6x or above
1.6x the previous close; NSE circuit limits are 20% for most stocks) and decides,
for each one:

1. Isolated bad tick: the price jumps and comes straight back. The day is
   marked suspect and excluded.
2. Confirmed split or bonus: Yahoo lists a split within 5 days whose ratio
   matches the jump within 20%. Earlier candles are scaled by 1/ratio.
3. Different-security segment: a jump of more than 3x either way with no split
   on record. Everything before the break is marked suspect, keeping the
   recent, current security.
4. Other unexplained breaks (demergers, partial adjustments): earlier candles
   are scaled by the observed ratio so returns stay continuous, and the reason
   is logged.

Results go to price_adjustment_factors and price_suspect_ranges, which the
price_history_clean view applies. Raw price_history is never modified.
"""

from dataclasses import dataclass
from datetime import date, timedelta
import logging
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

LOW_BREAK = 0.6
HIGH_BREAK = 1.6
SEGMENT_BREAK = 3.0
SPLIT_MATCH_TOLERANCE = 0.20
SPLIT_WINDOW_DAYS = 5


@dataclass
class PriceBreak:
    break_date: date
    prev_date: date
    prev_close: float
    close: float

    @property
    def ratio(self) -> float:
        return self.close / self.prev_close


@dataclass
class QualityAction:
    kind: str  # 'ADJUST' or 'SUSPECT'
    reason: str
    source: str
    effective_date: Optional[date] = None
    factor: Optional[float] = None
    observed_ratio: Optional[float] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


def detect_breaks(df: pd.DataFrame) -> List[PriceBreak]:
    """df has 'date' and 'close' sorted ascending."""
    closes = df["close"].astype(float).to_numpy()
    dates = list(df["date"])
    out = []
    for i in range(1, len(closes)):
        if closes[i - 1] <= 0:
            continue
        r = closes[i] / closes[i - 1]
        if r < LOW_BREAK or r > HIGH_BREAK:
            out.append(PriceBreak(dates[i], dates[i - 1], float(closes[i - 1]), float(closes[i])))
    return out


def _matching_split(brk: PriceBreak, splits: Dict[date, float]) -> Optional[float]:
    for d, ratio in splits.items():
        if ratio <= 0 or abs((d - brk.break_date).days) > SPLIT_WINDOW_DAYS:
            continue
        expected = 1.0 / ratio
        if abs(brk.ratio / expected - 1.0) <= SPLIT_MATCH_TOLERANCE:
            return ratio
    return None


def plan_actions(df: pd.DataFrame, splits: Optional[Dict[date, float]] = None) -> List[QualityAction]:
    """Decide what to do with every break in one company's daily series."""
    splits = splits or {}
    breaks = detect_breaks(df)
    if not breaks:
        return []

    dates = list(df["date"])
    idx_of = {d: i for i, d in enumerate(dates)}
    closes = df["close"].astype(float).to_numpy()
    actions: List[QualityAction] = []
    consumed = set()

    for n, brk in enumerate(breaks):
        if brk.break_date in consumed:
            continue
        i = idx_of[brk.break_date]

        # 1. Isolated bad tick: next close returns to within 15% of the pre-break close
        if i + 1 < len(closes) and abs(closes[i + 1] / brk.prev_close - 1.0) < 0.15:
            actions.append(QualityAction(
                kind="SUSPECT", source="detector", start_date=brk.break_date, end_date=brk.break_date,
                reason=f"Isolated bad tick: {brk.prev_close:.2f} -> {brk.close:.2f} -> {closes[i + 1]:.2f}",
            ))
            consumed.add(dates[i + 1])
            continue

        # 2. Confirmed split/bonus
        split = _matching_split(brk, splits)
        if split is not None:
            actions.append(QualityAction(
                kind="ADJUST", source="yahoo_splits", effective_date=brk.break_date,
                factor=1.0 / split, observed_ratio=brk.ratio,
                reason=f"Split/bonus 1:{split:g} confirmed by Yahoo; observed ratio {brk.ratio:.4f}",
            ))
            continue

        # 3. Different-security segment
        if brk.ratio > SEGMENT_BREAK or brk.ratio < 1.0 / SEGMENT_BREAK:
            actions.append(QualityAction(
                kind="SUSPECT", source="detector", start_date=dates[0], end_date=brk.prev_date,
                reason=(
                    f"Unexplained {brk.ratio:.2f}x break on {brk.break_date}; earlier candles likely belong "
                    f"to a different security and are excluded"
                ),
            ))
            continue

        # 4. Other unexplained break
        nearby = [r for d, r in splits.items() if abs((d - brk.break_date).days) <= SPLIT_WINDOW_DAYS]
        context = (
            f"Yahoo lists a 1:{nearby[0]:g} split here but the observed ratio does not match it"
            if nearby else "no split on record (possible demerger or partial adjustment)"
        )
        actions.append(QualityAction(
            kind="ADJUST", source="observed_ratio", effective_date=brk.break_date,
            factor=brk.ratio, observed_ratio=brk.ratio,
            reason=f"Unexplained {brk.ratio:.2f}x one-day move; {context}; earlier candles scaled by observed ratio",
        ))
    return actions


def fetch_yahoo_splits(symbol: str) -> Dict[date, float]:
    try:
        import yfinance as yf

        s = yf.Ticker(f"{symbol}.NS").splits
        return {k.date(): float(v) for k, v in s.items()}
    except Exception as ex:  # network or symbol issues: proceed without confirmation
        logger.warning("Could not fetch Yahoo splits for %s: %s", symbol, ex)
        return {}


def run_price_quality(connection, symbols: Optional[List[str]] = None, use_yahoo: bool = True) -> List[Dict]:
    """Detect breaks for every company (or `symbols`) and persist actions. Idempotent."""
    cur = connection.cursor()
    try:
        if symbols:
            cur.execute("SELECT company_id, symbol FROM companies WHERE symbol = ANY(%s)", (symbols,))
        else:
            cur.execute("SELECT company_id, symbol FROM companies ORDER BY symbol")
        companies = cur.fetchall()
        report = []
        for company_id, symbol in companies:
            cur.execute(
                """
                SELECT (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date, close_price
                FROM price_history
                WHERE company_id = %s AND timeframe = '1d'
                ORDER BY candle_datetime
                """,
                (company_id,),
            )
            rows = cur.fetchall()
            if len(rows) < 2:
                continue
            df = pd.DataFrame(rows, columns=["date", "close"])
            if not detect_breaks(df):
                continue
            splits = fetch_yahoo_splits(symbol) if use_yahoo else {}
            actions = plan_actions(df, splits)
            cur.execute("DELETE FROM price_adjustment_factors WHERE company_id = %s AND source <> 'manual'", (company_id,))
            cur.execute("DELETE FROM price_suspect_ranges WHERE company_id = %s", (company_id,))
            for a in actions:
                if a.kind == "ADJUST":
                    cur.execute(
                        """
                        INSERT INTO price_adjustment_factors
                            (company_id, effective_date, factor, reason, source, observed_ratio)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (company_id, effective_date) DO UPDATE
                        SET factor = EXCLUDED.factor, reason = EXCLUDED.reason,
                            source = EXCLUDED.source, observed_ratio = EXCLUDED.observed_ratio
                        """,
                        (company_id, a.effective_date, a.factor, a.reason[:200], a.source, a.observed_ratio),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO price_suspect_ranges (company_id, start_date, end_date, reason)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT DO NOTHING
                        """,
                        (company_id, a.start_date, a.end_date, a.reason[:300]),
                    )
                report.append({"symbol": symbol, **{k: v for k, v in a.__dict__.items() if v is not None}})
        connection.commit()
        return report
    except Exception:
        connection.rollback()
        raise
    finally:
        cur.close()
