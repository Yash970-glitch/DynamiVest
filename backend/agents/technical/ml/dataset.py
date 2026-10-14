"""
Point-in-time feature panel for the technical forecasting model.

Every feature on date t uses closes and volumes up to and including t only.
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
FEATURES: List[str] = [
    "r5", "r21", "r63", "r126", "mom_12_1",
    "vol21", "vol63", "vol_ratio",
    "rsi14", "dist_ema50", "dist_ema200", "drawdown_252",
    "volume_ratio", "gbm_drift",
]

# Candidate feature sets compared during model selection.
FEATURE_SETS: Dict[str, List[str]] = {
    "all_technical": [f"z_{f}" for f in FEATURES],
    "long_horizon": ["z_mom_12_1", "z_r126", "z_gbm_drift", "z_vol63", "z_drawdown_252"],
    "drift_only": ["z_gbm_drift"],
    "short_reversal": ["z_r5", "z_r21", "z_rsi14", "z_dist_ema50"],
}


def load_prices(connection, as_of: Optional[date] = None, company_ids: Optional[List[int]] = None) -> pd.DataFrame:
    """Daily clean closes and volumes for the universe, long format."""
    sql = """
        SELECT p.company_id, c.symbol, (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date AS d,
               p.close_price::float AS close, COALESCE(p.volume, 0)::float AS volume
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
    return pd.DataFrame(rows, columns=["company_id", "symbol", "date", "close", "volume"])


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


def _rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50.0)


def _per_stock_features(g: pd.DataFrame) -> pd.DataFrame:
    g = g.sort_values("date")
    c = g["close"].astype(float)
    lc = np.log(c)
    ret = lc.diff()
    out = pd.DataFrame(index=g.index)
    out["company_id"] = g["company_id"]
    out["symbol"] = g["symbol"]
    out["date"] = g["date"]
    out["close"] = c
    for n in (5, 21, 63, 126):
        out[f"r{n}"] = lc - lc.shift(n)
    out["mom_12_1"] = lc.shift(21) - lc.shift(252)
    out["vol21"] = ret.rolling(21).std()
    out["vol63"] = ret.rolling(63).std()
    out["vol_ratio"] = np.log(out["vol21"] / out["vol63"])
    out["rsi14"] = (_rsi(c) - 50.0) / 50.0
    out["dist_ema50"] = c / c.ewm(span=50, adjust=False).mean() - 1
    out["dist_ema200"] = c / c.ewm(span=200, adjust=False).mean() - 1
    out["drawdown_252"] = c / c.rolling(252, min_periods=63).max() - 1
    v = g["volume"].astype(float).replace(0, np.nan)
    out["volume_ratio"] = np.log(v.rolling(20).mean() / v.rolling(120).mean())
    # Inputs of the old GBM baseline (trailing 512-day drift and volatility)
    out["gbm_drift"] = ret.rolling(512, min_periods=6).mean().clip(-0.0015, 0.0020)
    out["gbm_vol"] = ret.rolling(512, min_periods=6).std().clip(0.008, 0.045)
    out["label"] = lc.shift(-HORIZON) - lc
    out["label_end_date"] = g["date"].shift(-HORIZON)
    out["n_obs"] = np.arange(1, len(g) + 1)
    return out


def build_panel(prices: pd.DataFrame, market: pd.Series, vix: pd.Series) -> pd.DataFrame:
    """Feature panel (one row per stock-date) with cross-sectional ranks and market context."""
    if prices.empty:
        return pd.DataFrame()
    panel = pd.concat(
        [_per_stock_features(g) for _, g in prices.groupby("company_id", sort=False)],
        ignore_index=True,
    )
    panel["date"] = pd.to_datetime(panel["date"])

    mkt = market.sort_index()
    mlog = np.log(mkt)
    mctx = pd.DataFrame({
        "mkt_r21": mlog - mlog.shift(21),
        "mkt_r63": mlog - mlog.shift(63),
        "mkt_vol21": mlog.diff().rolling(21).std(),
    })
    mctx["vix"] = (vix.reindex(mctx.index).ffill() / 100.0) if not vix.empty else np.nan
    # Align market context to stock dates using the last value known on or before each date
    panel = panel.sort_values("date")
    panel = pd.merge_asof(panel, mctx.reset_index().rename(columns={"index": "date"}).sort_values("date"),
                          on="date", direction="backward")
    panel["xs_r21"] = panel["r21"] - panel["mkt_r21"]
    panel["xs_r63"] = panel["r63"] - panel["mkt_r63"]

    panel = add_cross_sectional_z(panel)
    return panel.sort_values(["date", "company_id"]).reset_index(drop=True)


def add_cross_sectional_z(panel: pd.DataFrame) -> pd.DataFrame:
    """Per-date z-score of each feature, clipped to +/-4, missing as 0 (the day's average)."""
    by_date = panel.groupby("date")
    for f in FEATURES:
        m = by_date[f].transform("mean")
        sd = by_date[f].transform("std")
        panel[f"z_{f}"] = ((panel[f] - m) / sd).clip(-4, 4).fillna(0.0)
    return panel


def build_universe_panel(connection, as_of: Optional[date] = None) -> pd.DataFrame:
    prices = load_prices(connection, as_of=as_of)
    market = load_index(connection, "NIF500", as_of=as_of)
    vix = load_index(connection, "INDVIX", as_of=as_of)
    return build_panel(prices, market, vix)


def usable_rows(panel: pd.DataFrame, min_obs: int = 200) -> pd.Series:
    """Rows with enough history for every feature to be meaningful."""
    core = panel[["r126", "vol63", "dist_ema200", "mkt_r21"]].notna().all(axis=1)
    return core & (panel["n_obs"] >= min_obs) & (panel["vol21"] > 0)
