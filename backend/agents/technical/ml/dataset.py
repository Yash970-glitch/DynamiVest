"""
Point-in-time feature panel for the technical forecasting model.

Every feature on date t uses OHLCV and index values up to and including t only.
The label is the realised log return from t to t + HORIZON trading days, so a
sample dated t is only usable for training once t + HORIZON has passed.
"""

from datetime import date
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

HORIZON = 21

# Raw per-stock features. The model uses their per-date cross-sectional
# z-scores (prefix "z_"), so it ranks stocks against each other on the same day
# rather than trying to time the market.
BASE_FEATURES: List[str] = [
    "r5", "r21", "r63", "r126", "mom_12_1",
    "vol21", "vol63", "vol_ratio",
    "rsi14", "dist_ema50", "dist_ema200", "drawdown_252",
    "volume_ratio", "gbm_drift",
]

EXTRA_FEATURES: List[str] = [
    "r10", "sharpe_21", "sharpe_63", "down_vol_21", "up_days_21",
    "dist_ema20", "hl_range_21", "close_pos_21",
    "turnover_log", "amihud_21", "sec_r21", "sec_r63",
]

FEATURES: List[str] = BASE_FEATURES + EXTRA_FEATURES

FUND_FEATURES: List[str] = [
    "roe", "roce", "ebitda_margin", "pat_margin",
    "rev_yoy", "pat_yoy", "de", "cfo_pat",
    "earn_yld", "fcf_yld", "div_yld", "pb",
]

# Candidate feature sets compared during model selection.
FEATURE_SETS: Dict[str, List[str]] = {
    "tech_and_fundamental": [f"z_{f}" for f in FEATURES + FUND_FEATURES],
    "rich_technical": [f"z_{f}" for f in FEATURES],
    "all_technical": [f"z_{f}" for f in BASE_FEATURES],
    "long_horizon": ["z_mom_12_1", "z_r126", "z_gbm_drift", "z_vol63", "z_drawdown_252"],
    "drift_only": ["z_gbm_drift"],
    "short_reversal": ["z_r5", "z_r21", "z_rsi14", "z_dist_ema50"],
}


def load_prices(connection, as_of: Optional[date] = None, company_ids: Optional[List[int]] = None) -> pd.DataFrame:
    """Daily clean OHLCV and sector id for the universe, long format."""
    sql = """
        SELECT p.company_id, c.symbol, COALESCE(c.sector_id, 0) AS sector_id,
               (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date AS d,
               p.open_price::float AS open, p.high_price::float AS high,
               p.low_price::float AS low, p.close_price::float AS close,
               COALESCE(p.volume, 0)::float AS volume
        FROM price_history_clean p
        JOIN companies c ON c.company_id = p.company_id
        WHERE p.timeframe = '1d'
    """
    params: list = []
    if as_of is not None:
        sql += " AND (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date <= %s"
        params.append(as_of)
    if company_ids:
        sql += " AND p.company_id = ANY(%s)"
        params.append(company_ids)
    cur = connection.cursor()
    try:
        cur.execute(sql, params)
        rows = cur.fetchall()
    finally:
        cur.close()
    return pd.DataFrame(rows, columns=["company_id", "symbol", "sector_id", "date", "open", "high", "low", "close", "volume"])


def load_index(connection, symbol: str, as_of: Optional[date] = None) -> pd.Series:
    sql = """
        SELECT (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date AS d, p.close_price::float
        FROM index_price_history p JOIN market_indexes i ON i.index_id = p.index_id
        WHERE i.index_symbol = %s
    """
    params: list = [symbol]
    if as_of is not None:
        sql += " AND (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date <= %s"
        params.append(as_of)
    cur = connection.cursor()
    try:
        cur.execute(sql + " ORDER BY 1", params)
        rows = cur.fetchall()
    finally:
        cur.close()
    if not rows:
        return pd.Series(dtype=float)
    s = pd.Series([r[1] for r in rows], index=pd.to_datetime([r[0] for r in rows]))
    return s[~s.index.duplicated(keep="last")]


def load_fundamentals(connection, as_of: Optional[date] = None) -> pd.DataFrame:
    """Point-in-time annual fundamental ratios keyed by filing availability date."""
    sql = """
        SELECT company_id,
               COALESCE(result_date, period_end_date + INTERVAL '60 days')::date AS avail_date,
               roe::float, roce::float, ebitda_margin::float, pat_margin::float,
               revenue_yoy_growth::float, pat_yoy_growth::float,
               debt_to_equity::float, cfo_to_pat::float,
               earnings_yield::float, fcf_yield::float, dividend_yield::float, pb_ratio::float
        FROM fundamental_features
        WHERE period_type = 'annual'
    """
    params: list = []
    if as_of is not None:
        sql += " AND COALESCE(result_date, period_end_date + INTERVAL '60 days')::date <= %s"
        params.append(as_of)
    cur = connection.cursor()
    try:
        cur.execute(sql + " ORDER BY avail_date, company_id", params)
        rows = cur.fetchall()
    finally:
        cur.close()
    return pd.DataFrame(rows, columns=["company_id", "avail_date", *FUND_FEATURES])


def build_panel(prices: pd.DataFrame, market: pd.Series, vix: pd.Series,
                fundamentals: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """Vectorized feature panel (one row per stock-date) with cross-sectional z-scores and market context."""
    if prices.empty:
        return pd.DataFrame()

    p = prices.sort_values(["company_id", "date"]).reset_index(drop=True)
    p["date"] = pd.to_datetime(p["date"])
    cids = p["company_id"]
    c = p["close"].astype(float).clip(lower=1e-6)
    hi = p["high"].astype(float) if "high" in p else c
    lo = p["low"].astype(float) if "low" in p else c
    hi = hi.fillna(c)
    lo = lo.fillna(c)
    sec_id = p["sector_id"] if "sector_id" in p else pd.Series(0, index=p.index)

    lc = np.log(c)
    ret = lc.groupby(cids).diff()

    panel = pd.DataFrame({
        "company_id": cids,
        "symbol": p["symbol"],
        "sector_id": sec_id,
        "date": p["date"],
        "close": c,
        "n_obs": p.groupby("company_id", sort=False).cumcount() + 1,
    })

    for n in (5, 10, 21, 63, 126):
        panel[f"r{n}"] = lc - lc.groupby(cids).shift(n)
    panel["mom_12_1"] = lc.groupby(cids).shift(21) - lc.groupby(cids).shift(252)

    panel["vol21"] = ret.groupby(cids).rolling(21).std().reset_index(level=0, drop=True)
    panel["vol63"] = ret.groupby(cids).rolling(63).std().reset_index(level=0, drop=True)
    panel["vol_ratio"] = np.log((panel["vol21"] / panel["vol63"]).clip(1e-4, 100))
    panel["sharpe_21"] = panel["r21"] / (panel["vol21"].clip(1e-4) * np.sqrt(21))
    panel["sharpe_63"] = panel["r63"] / (panel["vol63"].clip(1e-4) * np.sqrt(63))

    neg_ret = ret.clip(upper=0.0)
    panel["down_vol_21"] = neg_ret.groupby(cids).rolling(21).std().reset_index(level=0, drop=True)
    panel["up_days_21"] = (ret > 0).astype(float).groupby(cids).rolling(21).mean().reset_index(level=0, drop=True)

    delta = c.groupby(cids).diff()
    gain = delta.clip(lower=0).groupby(cids).transform(lambda s: s.ewm(alpha=1 / 14, adjust=False).mean())
    loss = (-delta.clip(upper=0)).groupby(cids).transform(lambda s: s.ewm(alpha=1 / 14, adjust=False).mean())
    rs = gain / loss.replace(0, np.nan)
    panel["rsi14"] = ((100 - 100 / (1 + rs)).fillna(50.0) - 50.0) / 50.0

    ema20 = c.groupby(cids).transform(lambda s: s.ewm(span=20, adjust=False).mean())
    ema50 = c.groupby(cids).transform(lambda s: s.ewm(span=50, adjust=False).mean())
    ema200 = c.groupby(cids).transform(lambda s: s.ewm(span=200, adjust=False).mean())
    panel["dist_ema20"] = c / ema20 - 1
    panel["dist_ema50"] = c / ema50 - 1
    panel["dist_ema200"] = c / ema200 - 1

    hi252 = hi.groupby(cids).rolling(252, min_periods=63).max().reset_index(level=0, drop=True)
    panel["drawdown_252"] = c / hi252.clip(lower=1e-6) - 1

    hl_range = ((hi - lo) / c).clip(0, 0.5)
    panel["hl_range_21"] = hl_range.groupby(cids).rolling(21).mean().reset_index(level=0, drop=True)
    hi21 = hi.groupby(cids).rolling(21).max().reset_index(level=0, drop=True)
    lo21 = lo.groupby(cids).rolling(21).min().reset_index(level=0, drop=True)
    panel["close_pos_21"] = ((c - lo21) / (hi21 - lo21).clip(lower=1e-6)).clip(0, 1)

    v = p["volume"].astype(float).replace(0, np.nan)
    v20 = v.groupby(cids).rolling(20).mean().reset_index(level=0, drop=True)
    v120 = v.groupby(cids).rolling(120).mean().reset_index(level=0, drop=True)
    panel["volume_ratio"] = np.log((v20 / v120).clip(1e-4, 100))

    dvol = (c * v).clip(lower=1.0)
    panel["turnover_log"] = np.log(dvol.groupby(cids).rolling(21).mean().reset_index(level=0, drop=True).clip(lower=1.0))
    amihud = (ret.abs() / (dvol / 1e7)).clip(0, 100)
    panel["amihud_21"] = np.log1p(amihud.groupby(cids).rolling(21).mean().reset_index(level=0, drop=True))

    # Inputs of the GBM baseline (trailing 512-day drift and volatility)
    panel["gbm_drift"] = ret.groupby(cids).rolling(512, min_periods=6).mean().reset_index(level=0, drop=True).clip(-0.0015, 0.0020)
    panel["gbm_vol"] = ret.groupby(cids).rolling(512, min_periods=6).std().reset_index(level=0, drop=True).clip(0.008, 0.045)
    panel["label"] = lc.groupby(cids).shift(-HORIZON) - lc
    panel["label_end_date"] = p["date"].groupby(cids).shift(-HORIZON)

    mkt = market.sort_index()
    mlog = np.log(mkt)
    mctx = pd.DataFrame({
        "mkt_r21": mlog - mlog.shift(21),
        "mkt_r63": mlog - mlog.shift(63),
        "mkt_vol21": mlog.diff().rolling(21).std(),
    })
    mctx["vix"] = (vix.reindex(mctx.index).ffill() / 100.0) if not vix.empty else np.nan
    panel = panel.sort_values("date")
    panel = pd.merge_asof(
        panel, mctx.reset_index().rename(columns={"index": "date"}).sort_values("date"),
        on="date", direction="backward",
    )
    panel["xs_r21"] = panel["r21"] - panel["mkt_r21"]
    panel["xs_r63"] = panel["r63"] - panel["mkt_r63"]

    for col in ("r21", "r63"):
        panel[f"sec_{col}"] = panel[col] - panel.groupby(["date", "sector_id"])[col].transform("mean")

    if fundamentals is not None and not fundamentals.empty:
        ff = fundamentals.copy()
        ff["date"] = pd.to_datetime(ff["avail_date"])
        ff = ff.drop(columns=["avail_date"]).sort_values(["date", "company_id"])
        panel = panel.sort_values(["date", "company_id"])
        panel = pd.merge_asof(panel, ff, on="date", by="company_id", direction="backward")
    else:
        for f in FUND_FEATURES:
            panel[f] = np.nan

    panel = add_cross_sectional_z(panel)
    return panel.sort_values(["date", "company_id"]).reset_index(drop=True)


def add_cross_sectional_z(panel: pd.DataFrame) -> pd.DataFrame:
    """Per-date z-score of each feature, clipped to +/-4, missing as 0 (the day's average)."""
    by_date = panel.groupby("date")
    for f in FEATURES + FUND_FEATURES:
        m = by_date[f].transform("mean")
        sd = by_date[f].transform("std")
        panel[f"z_{f}"] = ((panel[f] - m) / sd).clip(-4, 4).fillna(0.0)
    return panel


def build_universe_panel(connection, as_of: Optional[date] = None) -> pd.DataFrame:
    prices = load_prices(connection, as_of=as_of)
    market = load_index(connection, "NIF500", as_of=as_of)
    vix = load_index(connection, "INDVIX", as_of=as_of)
    fundamentals = load_fundamentals(connection, as_of=as_of)
    return build_panel(prices, market, vix, fundamentals=fundamentals)


def usable_rows(panel: pd.DataFrame, min_obs: int = 200) -> pd.Series:
    """Rows with enough history for every feature to be meaningful."""
    core = panel[["r126", "vol63", "dist_ema200", "mkt_r21"]].notna().all(axis=1)
    return core & (panel["n_obs"] >= min_obs) & (panel["vol21"] > 0)
