"""
Technical page endpoints: one stock's full technical picture (agent output,
price history, setup history, the agent's past forecast record) and a scanner
that ranks the universe by a transparent technical strength score.

Probabilities shown here are empirical frequencies from the database: how
often stocks in the same setup were higher 20 trading days later. They are
measured, not predicted, and the page says so.
"""

import threading
import time
from datetime import date
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from backend.agents.common.symbol_resolver import resolve_company
from backend.database.connection import get_connection

router = APIRouter(prefix="/technicals", tags=["Technicals"])

HORIZON = 20  # trading days for forward returns

# Setups the scanner can filter on. Each is a boolean rule on one feature row.
SETUPS = {
    "strong_uptrend": ("Strong uptrend", "Price above EMA 20 > EMA 50 > EMA 200"),
    "near_high": ("Near 52-week high", "Within 5% of the 52-week high"),
    "pullback_in_uptrend": ("Pullback in uptrend", "Above EMA 200, RSI under 45"),
    "momentum_leader": ("Momentum leader", "Top 10% 60-day return, above EMA 50"),
    "volume_breakout": ("Volume breakout", "Volume 2x the 20-day average on an up week"),
    "oversold": ("Oversold", "RSI under 30"),
    "downtrend": ("Downtrend", "Price below EMA 20 < EMA 50 < EMA 200"),
}

_CACHE: Dict[str, Any] = {"t": 0.0, "key": None, "frame": None, "stats": None}
_LOCK = threading.Lock()


def _f(v) -> Optional[float]:
    if v is None:
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if not np.isfinite(x) else x


def _load_frame() -> pd.DataFrame:
    """Every stored technical feature row with its close and 20-day forward return."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT f.company_id, (f.feature_datetime AT TIME ZONE 'Asia/Kolkata')::date AS d,
                   f.price_vs_ema20, f.price_vs_ema50, f.price_vs_ema200, f.ema20_vs_ema50, f.ema50_vs_ema200,
                   f.return_5d, f.return_20d, f.return_60d, f.rsi_14, f.macd_histogram, f.atr_pct,
                   f.volatility_20d, f.drawdown_252d, f.volume_ratio_20d, p.close_price
            FROM technical_features f
            JOIN price_history_clean p ON p.company_id = f.company_id AND p.timeframe = '1d'
                 AND p.candle_datetime = f.feature_datetime
            WHERE f.timeframe = '1d'
            """
        )
        cols = [d[0] for d in cur.description]
        df = pd.DataFrame(cur.fetchall(), columns=cols)
    finally:
        conn.close()
    for c in cols[2:]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.sort_values(["company_id", "d"]).reset_index(drop=True)
    df["fwd20"] = df.groupby("company_id")["close_price"].shift(-HORIZON) / df["close_price"] - 1
    return _score(df)


def _score(df: pd.DataFrame) -> pd.DataFrame:
    """Technical strength score (0-100) built from cross-sectional ranks on each date."""
    trend = ((df["price_vs_ema20"] > 0).astype(int) + (df["ema20_vs_ema50"] > 0).astype(int)
             + (df["ema50_vs_ema200"] > 0).astype(int) + (df["price_vs_ema200"] > 0).astype(int)) / 4
    g = df.groupby("d")
    mom = g["return_60d"].rank(pct=True)
    high = g["drawdown_252d"].rank(pct=True)  # drawdown closer to 0 ranks higher
    rsi = (1 - (df["rsi_14"] - 60).abs() / 40).clip(0, 1)
    vol = ((df["volume_ratio_20d"] > 1.2) & (df["return_5d"] > 0)).astype(float)
    df["score"] = (100 * (0.40 * trend + 0.25 * mom.fillna(0.5) + 0.20 * high.fillna(0.5)
                          + 0.10 * rsi.fillna(0.5) + 0.05 * vol)).round(1)
    df["trend_points"] = (trend * 4).astype(int)
    df["mom_pct"] = mom
    df["setup_strong_uptrend"] = (df["price_vs_ema20"] > 0) & (df["ema20_vs_ema50"] > 0) & (df["ema50_vs_ema200"] > 0)
    df["setup_near_high"] = df["drawdown_252d"] > -0.05
    df["setup_pullback_in_uptrend"] = (df["price_vs_ema200"] > 0) & (df["rsi_14"] < 45)
    df["setup_momentum_leader"] = (mom > 0.9) & (df["price_vs_ema50"] > 0)
    df["setup_volume_breakout"] = (df["volume_ratio_20d"] >= 2) & (df["return_5d"] > 0)
    df["setup_oversold"] = df["rsi_14"] < 30
    df["setup_downtrend"] = (df["price_vs_ema20"] < 0) & (df["ema20_vs_ema50"] < 0) & (df["ema50_vs_ema200"] < 0)
    return df


def _stats(x: pd.Series) -> Dict[str, Any]:
    x = x.dropna()
    if len(x) < 30:
        return {"n": int(len(x)), "p_up": None, "median": None, "mean": None, "p10": None, "p90": None}
    return {
        "n": int(len(x)), "p_up": round(float((x > 0).mean()) * 100, 1),
        "median": round(float(x.median()) * 100, 2), "mean": round(float(x.mean()) * 100, 2),
        "p10": round(float(x.quantile(0.1)) * 100, 2), "p90": round(float(x.quantile(0.9)) * 100, 2),
    }


def _frame():
    """Cached feature frame and setup statistics; rebuilt when new features land or after an hour."""
    with _LOCK:
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT MAX(feature_datetime), COUNT(*) FROM technical_features")
            key = tuple(cur.fetchone())
        finally:
            conn.close()
        if _CACHE["frame"] is not None and _CACHE["key"] == key and time.time() - _CACHE["t"] < 3600:
            return _CACHE["frame"], _CACHE["stats"]
        df = _load_frame()
        hist = df[df["fwd20"].notna()]
        stats = {"base": _stats(hist["fwd20"]), "setups": {}, "score_deciles": []}
        for k in SETUPS:
            stats["setups"][k] = _stats(hist.loc[hist[f"setup_{k}"], "fwd20"])
        dec = pd.qcut(hist["score"], 10, labels=False, duplicates="drop")
        for i, grp in hist.groupby(dec):
            s = _stats(grp["fwd20"])
            s.update(decile=int(i) + 1, score_from=round(float(grp["score"].min()), 1), score_to=round(float(grp["score"].max()), 1))
            stats["score_deciles"].append(s)
        stats["from"], stats["to"] = str(hist["d"].min()), str(hist["d"].max())
        _CACHE.update(t=time.time(), key=key, frame=df, stats=stats)
        return df, stats


def _row_out(r, names: Dict[int, tuple]) -> Dict[str, Any]:
    sym, name, sector = names.get(int(r["company_id"]), (None, None, None))
    return {
        "symbol": sym, "name": name, "sector": sector, "date": str(r["d"]),
        "close": _f(r["close_price"]), "score": _f(r["score"]), "trend_points": int(r["trend_points"]),
        "return_5d": _f(r["return_5d"] * 100 if r["return_5d"] is not None else None),
        "return_20d": _f(r["return_20d"] * 100 if r["return_20d"] is not None else None),
        "return_60d": _f(r["return_60d"] * 100 if r["return_60d"] is not None else None),
        "rsi": _f(r["rsi_14"]), "from_high": _f(r["drawdown_252d"] * 100 if r["drawdown_252d"] is not None else None),
        "volume_ratio": _f(r["volume_ratio_20d"]), "atr_pct": _f(r["atr_pct"] * 100 if r["atr_pct"] is not None else None),
        "above_ema200": bool(r["price_vs_ema200"] > 0) if pd.notna(r["price_vs_ema200"]) else None,
        "setups": [k for k in SETUPS if bool(r[f"setup_{k}"])],
    }


def _names() -> Dict[int, tuple]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT c.company_id, c.symbol, c.company_name, s.sector_name FROM companies c LEFT JOIN sectors s ON s.sector_id = c.sector_id")
        return {r[0]: (r[1], r[2], r[3]) for r in cur.fetchall()}
    finally:
        conn.close()


@router.get("/scan", summary="Rank the universe by technical strength on the latest feature date")
def scan(setup: Optional[str] = Query(None), limit: int = Query(500, ge=1, le=600)):
    if setup and setup not in SETUPS:
        raise HTTPException(status_code=400, detail=f"Unknown setup '{setup}'")
    df, stats = _frame()
    last = df["d"].max()
    cur = df[df["d"] == last].copy()
    if setup:
        cur = cur[cur[f"setup_{setup}"]]
    cur = cur.sort_values("score", ascending=False).head(limit)
    names = _names()
    latest = df[df["d"] == last]
    counts = {k: int(latest[f"setup_{k}"].sum()) for k in SETUPS}
    return {
        "as_of": str(last), "universe": int(len(latest)),
        "rows": [_row_out(r, names) for _, r in cur.iterrows()],
        "setups": [{"key": k, "label": v[0], "rule": v[1], "count_today": counts[k], "history": stats["setups"][k]} for k, v in SETUPS.items()],
        "base_rate": stats["base"], "score_deciles": stats["score_deciles"],
        "history_window": {"from": stats["from"], "to": stats["to"], "horizon_days": HORIZON},
        "score_method": "40% trend alignment (price, EMA 20/50/200 stack), 25% 60-day momentum rank, 20% closeness to the 52-week high (rank), 10% RSI near 60, 5% volume confirmation.",
    }


def _symbol_stats(df: pd.DataFrame, company_id: int, stats: Dict[str, Any]) -> Dict[str, Any]:
    mine = df[df["company_id"] == company_id]
    if mine.empty:
        return {}
    now = mine.iloc[-1]
    hist = mine[mine["fwd20"].notna()]
    setups_now = [k for k in SETUPS if bool(now[f"setup_{k}"])]
    out = {
        "row": _row_out(now, _names()),
        "rank": int((df[df["d"] == now["d"]]["score"] > now["score"]).sum()) + 1,
        "universe": int((df["d"] == now["d"]).sum()),
        "own_base": _stats(hist["fwd20"]),
        "setups": [],
        "score_band": None,
        "score_history": [{"d": str(d), "score": _f(s)} for d, s in zip(mine["d"].tail(250), mine["score"].tail(250))],
    }
    for k in setups_now:
        own = _stats(hist.loc[hist[f"setup_{k}"], "fwd20"])
        out["setups"].append({"key": k, "label": SETUPS[k][0], "rule": SETUPS[k][1], "this_stock": own, "all_stocks": stats["setups"][k]})
    # How this stock behaved when its strength score was in the same band
    band = (max(0, now["score"] - 7.5), now["score"] + 7.5)
    sel = hist[(hist["score"] >= band[0]) & (hist["score"] <= band[1])]
    out["score_band"] = {"from": round(band[0], 1), "to": round(band[1], 1), "this_stock": _stats(sel["fwd20"]),
                         "all_stocks": _stats(df[(df["score"] >= band[0]) & (df["score"] <= band[1])]["fwd20"])}
    # Forward-return distribution for this stock (histogram of 20-day outcomes)
    x = hist["fwd20"].dropna() * 100
    if len(x) >= 30:
        edges = np.linspace(np.percentile(x, 1), np.percentile(x, 99), 25)
        counts, _ = np.histogram(x.clip(edges[0], edges[-1]), bins=edges)
        out["distribution"] = {"edges": [round(float(e), 2) for e in edges], "counts": [int(c) for c in counts]}
    return out


PATTERN_COLS = ["price_vs_ema20", "price_vs_ema50", "price_vs_ema200", "return_5d", "return_20d", "rsi_14",
                "macd_histogram", "atr_pct", "volatility_20d", "drawdown_252d", "volume_ratio_20d"]


def _analog_projection(mine: pd.DataFrame, seq: int = 10, top_k: int = 15, buffer: int = 60) -> Optional[Dict[str, Any]]:
    """
    The price paths that followed this stock's most similar past setups.

    Uses the same matching as the Technical agent's pattern model (cosine
    similarity of the last 10 days of 11 z-scored indicators, non-overlapping
    episodes, top 15), then keeps the actual 20-day close path after each
    match. The projection is the day-by-day median of those real paths.
    """
    df = mine.reset_index(drop=True)
    n = len(df)
    if n < seq + buffer:
        return None
    m = df[PATTERN_COLS].fillna(0.0).astype(float).values
    sd = m.std(axis=0)
    sd[sd == 0] = 1.0
    z = (m - m.mean(axis=0)) / sd
    cur = z[-seq:].flatten()
    cn = np.linalg.norm(cur) or 1.0
    cands = []
    for i in range(seq, n - seq - buffer):
        v = z[i - seq:i].flatten()
        vn = np.linalg.norm(v)
        if vn == 0:
            continue
        sim = float(cur @ v / (cn * vn))
        if sim > 0.30:
            cands.append((sim, i))
    cands.sort(reverse=True)
    picked: List[tuple] = []
    for c in cands:
        if all(abs(c[1] - p[1]) > max(seq, 20) for p in picked):
            picked.append(c)
        if len(picked) >= top_k:
            break
    closes = df["close_price"].astype(float).values
    paths, eps = [], []
    for sim, i in picked:
        if i + HORIZON >= n or closes[i] <= 0:
            continue
        path = closes[i:i + HORIZON + 1] / closes[i]
        paths.append(path)
        eps.append({"date": str(df.loc[i, "d"]), "similarity": round((sim + 1) / 2, 3),
                    "return_20d": round(float(path[-1] - 1) * 100, 2),
                    "path": [round(float(x - 1) * 100, 3) for x in path]})
    if len(paths) < 3:
        return None
    arr = np.vstack(paths)
    q = lambda p: [round(float(x - 1) * 100, 3) for x in np.percentile(arr, p, axis=0)]
    finals = arr[:, -1] - 1
    return {
        "method": "Median of the actual 20-day price paths after this stock's most similar past setups "
                  "(same matching as the Technical agent: last 10 days of 11 indicators, non-overlapping episodes).",
        "episodes": eps, "count": len(paths),
        "median": q(50), "p25": q(25), "p75": q(75),
        "up_count": int((finals > 0).sum()),
        "median_final": round(float(np.median(finals)) * 100, 2),
    }


@router.get("/{symbol}", summary="Full technical picture for one stock")
def stock(symbol: str, refresh: bool = False, years: int = Query(5, ge=1, le=10)):
    from backend.api.routes.insights import technical as technical_endpoint

    conn = get_connection()
    try:
        c = resolve_company(conn, symbol)
        if c is None:
            raise HTTPException(status_code=404, detail=f"Unknown company '{symbol}'")
        cur = conn.cursor()
        cur.execute(
            """
            SELECT (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date, open_price, high_price, low_price, close_price, volume
            FROM price_history_clean WHERE company_id = %s AND timeframe = '1d'
              AND candle_datetime > (SELECT MAX(candle_datetime) FROM price_history_clean WHERE company_id = %s) - make_interval(years => %s)
            ORDER BY 1
            """,
            (c.company_id, c.company_id, years),
        )
        candles = [{"d": r[0].isoformat(), "o": _f(r[1]), "h": _f(r[2]), "l": _f(r[3]), "c": _f(r[4]), "v": r[5]} for r in cur.fetchall()]
        cur.execute(
            """
            SELECT forecast_date, horizon_days, base_price, predicted_return_pct, lower_bound_10th, upper_bound_90th, technical_bias,
                   pattern_prob_up, realized_return_pct, directional_correct, interval_covered, evaluation_status
            FROM technical_forecast_evaluations WHERE company_id = %s ORDER BY forecast_date DESC LIMIT 60
            """,
            (c.company_id,),
        )
        evals = [
            {"date": str(r[0]), "horizon": r[1], "base": _f(r[2]), "pred_pct": _f(r[3]), "lo": _f(r[4]), "hi": _f(r[5]),
             "bias": r[6], "p_up": _f(r[7]), "realized_pct": _f(r[8]), "hit": r[9], "covered": r[10], "status": r[11]}
            for r in cur.fetchall()
        ]
        cur.execute("SELECT s.sector_name FROM companies co LEFT JOIN sectors s ON s.sector_id = co.sector_id WHERE co.company_id = %s", (c.company_id,))
        sector = (cur.fetchone() or [None])[0]
    finally:
        conn.close()
    agent = technical_endpoint(c.symbol, refresh=refresh)
    df, stats = _frame()
    projection = _analog_projection(df[df["company_id"] == c.company_id])
    done = [e for e in evals if e["hit"] is not None]
    return {
        "symbol": c.symbol, "name": c.company_name, "sector": sector,
        "candles": candles, "agent": agent,
        "setup_history": _symbol_stats(df, c.company_id, stats),
        "projection": projection,
        "base_rate": stats["base"], "history_window": {"from": stats["from"], "to": stats["to"], "horizon_days": HORIZON},
        "forecast_record": {
            "evaluated": len(done), "hits": sum(1 for e in done if e["hit"]),
            "covered": sum(1 for e in done if e["covered"]), "items": evals[:20],
        },
    }
