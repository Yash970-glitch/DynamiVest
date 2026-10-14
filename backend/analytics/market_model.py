"""
Market-model analytics: how a stock moves relative to its index and sector,
and how it reacts to news (event study).

Relative behaviour
- beta, correlation, R^2 and idiosyncratic volatility against NIFTY 50 and the
  mapped sector index, over 1 and 3 years of daily returns;
- annualised alpha (market-model intercept), up/down capture, tracking error;
- relative strength vs the index over 1, 3, 6 and 12 months;
- rolling 63-day beta series for charts;
- recent abnormal returns (cumulative, last 21 and 63 sessions).

Event study (MacKinlay 1997)
- event day 0 = first trading session at or after publication (IST); items
  published after 15:30 IST start on the next session;
- market model fitted on sessions [-260, -21] before the event (>= 120 needed);
- abnormal return AR = r_stock - (alpha + beta * r_index);
- cumulative abnormal returns for windows [-5,-1], [0,0], [0,1], [0,5], [0,20];
- aggregation per group reports n, mean, median, t-stat and share positive.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

IST = timezone(timedelta(hours=5, minutes=30))
MARKET_CLOSE = time(15, 30)
WINDOWS: Dict[str, Tuple[int, int]] = {
    "car_pre_5": (-5, -1), "car_0": (0, 0), "car_0_1": (0, 1), "car_0_5": (0, 5), "car_0_20": (0, 20),
}


def daily_returns(closes: pd.Series) -> pd.Series:
    s = closes.sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return np.log(s).diff().dropna()


def _ols(y: np.ndarray, x: np.ndarray) -> Tuple[float, float, float]:
    """alpha, beta, residual std."""
    xm, ym = x.mean(), y.mean()
    vx = ((x - xm) ** 2).sum()
    beta = float(((x - xm) * (y - ym)).sum() / vx) if vx > 0 else 0.0
    alpha = float(ym - beta * xm)
    resid = y - alpha - beta * x
    return alpha, beta, float(resid.std(ddof=2)) if len(y) > 2 else 0.0


def relative_behaviour(stock: pd.Series, index: pd.Series, label: str = "NIFTY 50") -> Dict:
    """stock and index are close-price series indexed by date."""
    rs, ri = daily_returns(stock), daily_returns(index)
    df = pd.concat([rs.rename("s"), ri.rename("m")], axis=1, join="inner").dropna()
    out: Dict = {"benchmark": label, "observations": int(len(df))}
    if len(df) < 60:
        out["note"] = "Fewer than 60 overlapping sessions"
        return out
    for tag, n in (("1y", 252), ("3y", 756)):
        d = df.tail(n)
        if len(d) < 120:
            continue
        a, b, sd = _ols(d["s"].to_numpy(), d["m"].to_numpy())
        corr = float(np.corrcoef(d["s"], d["m"])[0, 1])
        up, down = d[d["m"] > 0], d[d["m"] < 0]
        out[tag] = {
            "beta": round(b, 3),
            "correlation": round(corr, 3),
            "r_squared": round(corr ** 2, 3),
            "alpha_annual_pct": round(a * 252 * 100, 2),
            "idiosyncratic_vol_pct": round(float(sd * np.sqrt(252) * 100), 2),
            "tracking_error_pct": round(float((d["s"] - d["m"]).std() * np.sqrt(252) * 100), 2),
            "up_capture": round(float(up["s"].mean() / up["m"].mean()), 3) if len(up) > 20 else None,
            "down_capture": round(float(down["s"].mean() / down["m"].mean()), 3) if len(down) > 20 else None,
            "sessions": int(len(d)),
        }
    # Relative strength (log-return difference)
    rel = {}
    for tag, n in (("1m", 21), ("3m", 63), ("6m", 126), ("12m", 252)):
        if len(df) >= n:
            d = df.tail(n)
            rel[tag] = round(float((d["s"].sum() - d["m"].sum()) * 100), 2)
    out["relative_strength_pct"] = rel
    # Abnormal returns over recent windows using a model fitted before them
    est = df.iloc[:-63].tail(250) if len(df) > 63 + 120 else None
    if est is not None and len(est) >= 120:
        a, b, _ = _ols(est["s"].to_numpy(), est["m"].to_numpy())
        ar = df["s"] - (a + b * df["m"])
        out["abnormal_return_pct"] = {
            "last_21": round(float(ar.tail(21).sum() * 100), 2),
            "last_63": round(float(ar.tail(63).sum() * 100), 2),
        }
    # Rolling 63-day beta (weekly samples) for charting
    cov = df["s"].rolling(63).cov(df["m"])
    var = df["m"].rolling(63).var()
    rb = (cov / var).dropna().iloc[::5].tail(150)
    out["rolling_beta_63d"] = [{"date": str(pd.Timestamp(k).date()), "beta": round(float(v), 3)} for k, v in rb.items()]
    return out


def event_day_index(trading_days: pd.DatetimeIndex, published_at: datetime) -> Optional[int]:
    """Position of the first session at or after publication (after-hours -> next session)."""
    local = published_at.astimezone(IST)
    d = pd.Timestamp(local.date())
    if local.time() > MARKET_CLOSE:
        d = d + pd.Timedelta(days=1)
    pos = trading_days.searchsorted(d)
    return int(pos) if pos < len(trading_days) else None


@dataclass
class EventResult:
    event_day: date
    beta: float
    sigma: float
    cars: Dict[str, Optional[float]]


def event_returns(stock: pd.Series, index: pd.Series, published_at: datetime) -> Optional[EventResult]:
    rs, ri = daily_returns(stock), daily_returns(index)
    df = pd.concat([rs.rename("s"), ri.rename("m")], axis=1, join="inner").dropna()
    if len(df) < 150:
        return None
    days = pd.DatetimeIndex(df.index)
    t0 = event_day_index(days, published_at)
    if t0 is None or t0 < 140:
        return None
    est = df.iloc[max(0, t0 - 260): t0 - 20]
    if len(est) < 120:
        return None
    a, b, sd = _ols(est["s"].to_numpy(), est["m"].to_numpy())
    ar = (df["s"] - (a + b * df["m"])).to_numpy()
    cars = {}
    for name, (lo, hi) in WINDOWS.items():
        if t0 + lo < 0 or t0 + hi >= len(ar):
            cars[name] = None
        else:
            cars[name] = float(ar[t0 + lo: t0 + hi + 1].sum())
    return EventResult(days[t0].date(), b, sd, cars)


def summarise(values: Sequence[float]) -> Dict:
    v = np.array([x for x in values if x is not None and np.isfinite(x)], dtype=float)
    if len(v) == 0:
        return {"n": 0}
    out = {"n": int(len(v)), "mean_pct": round(float(v.mean() * 100), 3), "median_pct": round(float(np.median(v) * 100), 3),
           "share_positive": round(float((v > 0).mean()), 3)}
    if len(v) > 2 and v.std(ddof=1) > 0:
        out["t_stat"] = round(float(v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))), 2)
    return out
