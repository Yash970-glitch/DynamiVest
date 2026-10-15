"""
Dashboard endpoints for the web app's home page: index quotes and returns,
index candles, market pulse (regime, breadth, volatility, sentiment), the
news feed, agent coverage and data freshness.

Every number is read from Postgres. Nothing here is live market data: index
prices end on the last loaded trading day and stock prices may end earlier,
so each block carries its own "as of" date.
"""

import logging
import threading
import time
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.database.connection import get_connection

log = logging.getLogger(__name__)
router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

# Display metadata for the indices stored in market_indexes. Order is the
# order the home page shows them in.
INDEX_META: Dict[str, Dict[str, Any]] = {
    "NIF50": {"name": "NIFTY 50", "group": "broad", "major": True},
    "SNSXSENSEX": {"name": "SENSEX", "group": "broad", "major": True},
    "NIFBAN": {"name": "NIFTY BANK", "group": "sector", "major": True},
    "NIF500": {"name": "NIFTY 500", "group": "broad", "major": True},
    "NIFMID100": {"name": "NIFTY MIDCAP 100", "group": "broad", "major": True},
    "NIFFINSER": {"name": "NIFTY FIN SERVICE", "group": "sector", "major": True},
    "INDVIX": {"name": "INDIA VIX", "group": "volatility", "major": True},
    "NIFIT": {"name": "NIFTY IT", "group": "sector"},
    "NIFAUT": {"name": "NIFTY AUTO", "group": "sector"},
    "NIFPHA": {"name": "NIFTY PHARMA", "group": "sector"},
    "NIFFMC": {"name": "NIFTY FMCG", "group": "sector"},
    "NIFMET": {"name": "NIFTY METAL", "group": "sector"},
    "NIFREA": {"name": "NIFTY REALTY", "group": "sector"},
    "NIFENE": {"name": "NIFTY ENERGY", "group": "thematic"},
    "NIFINF": {"name": "NIFTY INFRA", "group": "thematic"},
    "NIFCONDUR": {"name": "NIFTY CONSUMER DURABLES", "group": "sector"},
    "NIFOILGAS": {"name": "NIFTY OIL & GAS", "group": "sector"},
    "NIFCHE": {"name": "NIFTY CHEMICALS", "group": "sector"},
    "NIFSMA100": {"name": "NIFTY SMALLCAP 100", "group": "broad"},
    "GOLD": {"name": "Gold (COMEX, USD)", "group": "commodity"},
    "SILVER": {"name": "Silver (COMEX, USD)", "group": "commodity"},
    "CRUDEOIL": {"name": "Crude Oil WTI (USD)", "group": "commodity"},
    "COPPER": {"name": "Copper (COMEX, USD)", "group": "commodity"},
    "USDINR": {"name": "USD / INR", "group": "fx"},
}
MIN_HISTORY = 30  # indices with fewer daily candles are listed as unavailable

# Calendar-day lookbacks for period returns, TradingView style.
PERIODS = {"1W": 7, "1M": 30, "3M": 91, "6M": 182, "1Y": 365, "3Y": 3 * 365, "5Y": 5 * 365}


def _f(v) -> Optional[float]:
    return None if v is None else float(v)


def _pct(a: Optional[float], b: Optional[float]) -> Optional[float]:
    if a is None or b is None or b == 0:
        return None
    return round((a / b - 1.0) * 100.0, 3)


def _ema(values: List[float], span: int) -> Optional[float]:
    if len(values) < span:
        return None
    k = 2.0 / (span + 1)
    e = sum(values[:span]) / span
    for v in values[span:]:
        e = v * k + e * (1 - k)
    return e


def _index_series(cur) -> Dict[str, Dict[str, Any]]:
    cur.execute(
        """
        SELECT i.index_symbol, i.index_name, i.index_type,
               (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date AS d, p.close_price
        FROM market_indexes i
        LEFT JOIN index_price_history p ON p.index_id = i.index_id AND p.timeframe = '1d'
        ORDER BY i.index_symbol, d
        """
    )
    out: Dict[str, Dict[str, Any]] = {}
    for sym, name, typ, d, c in cur.fetchall():
        s = out.setdefault(sym, {"db_name": name, "type": typ, "dates": [], "closes": []})
        if d is not None and c is not None:
            s["dates"].append(d)
            s["closes"].append(float(c))
    return out


GAP_DAYS = 6  # calendar days between candles above which a series has a hole


def _base_close(dates: List[date], closes: List[float], target: date, period_days: int) -> Optional[float]:
    """Close on or before `target`, but only if that candle is near `target`.

    Several sector indices have no candles between mid-July and October; a
    "1 week" return measured against a July close would be wrong, so it is
    reported as unavailable instead.
    """
    lo, hi, ans = 0, len(dates) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if dates[mid] <= target:
            ans, lo = mid, mid + 1
        else:
            hi = mid - 1
    if ans is None or (target - dates[ans]).days > max(GAP_DAYS, period_days // 10):
        return None
    return closes[ans]


def _close_on_or_before(dates: List[date], closes: List[float], target: date) -> Optional[float]:
    lo, hi = 0, len(dates) - 1
    ans = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if dates[mid] <= target:
            ans = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if ans is None:
        return None
    return closes[ans]


def _quote(sym: str, s: Dict[str, Any], spark_days: int = 60) -> Dict[str, Any]:
    meta = INDEX_META.get(sym, {"name": s["db_name"], "group": "other"})
    dates, closes = s["dates"], s["closes"]
    q: Dict[str, Any] = {
        "symbol": sym, "name": meta["name"], "group": meta["group"], "major": bool(meta.get("major")),
        "available": len(closes) >= MIN_HISTORY, "candles": len(closes),
    }
    if not closes:
        return q
    last, last_d = closes[-1], dates[-1]
    prev = closes[-2] if len(closes) > 1 else None
    prev_d = dates[-2] if len(dates) > 1 else None
    # A hole just before the last candle makes the "daily" change span weeks.
    gap = prev_d is not None and (last_d - prev_d).days > GAP_DAYS
    q.update({
        "last": last, "as_of": last_d, "prev_close": prev, "prev_date": prev_d,
        "change": None if prev is None or gap else round(last - prev, 4),
        "change_pct": None if gap else _pct(last, prev),
        "gap": {"from": prev_d, "to": last_d, "days": (last_d - prev_d).days} if gap else None,
    })
    if not q["available"]:
        return q
    rets = {"1D": q["change_pct"]}
    for k, days in PERIODS.items():
        target = last_d - timedelta(days=days)
        rets[k] = _pct(last, _base_close(dates, closes, target, days)) if dates[0] <= target else None
    rets["YTD"] = _pct(last, _base_close(dates, closes, date(last_d.year - 1, 12, 31), 365))
    year = [c for d, c in zip(dates, closes) if d > last_d - timedelta(days=365)]
    ema50, ema200 = _ema(closes, 50), _ema(closes, 200)
    q.update({
        "returns": rets,
        "high_52w": max(year), "low_52w": min(year),
        "from_52w_high_pct": _pct(last, max(year)),
        "above_ema50": None if ema50 is None else last > ema50,
        "above_ema200": None if ema200 is None else last > ema200,
        "spark": closes[-spark_days:],
    })
    return q


@router.get("/indices", summary="Quotes and period returns for every stored index")
def indices():
    conn = get_connection()
    try:
        cur = conn.cursor()
        series = _index_series(cur)
        order = list(INDEX_META) + sorted(s for s in series if s not in INDEX_META)
        return [_quote(s, series[s]) for s in order if s in series]
    finally:
        conn.close()


@router.get("/indices/{symbol}/candles", summary="Daily OHLCV for one index, with summary stats")
def index_candles(symbol: str):
    sym = symbol.upper()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT index_id, index_name, index_sub_type FROM market_indexes WHERE index_symbol = %s", (sym,))
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"Unknown index '{symbol}'")
        index_id, db_name, sub_type = row
        cur.execute(
            """
            SELECT (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date, open_price, high_price, low_price, close_price, volume
            FROM index_price_history WHERE index_id = %s AND timeframe = '1d' ORDER BY 1
            """,
            (index_id,),
        )
        rows = cur.fetchall()
        cur.execute(
            "SELECT COUNT(*) FROM index_constituents WHERE index_id = %s AND effective_to IS NULL", (index_id,)
        )
        n_const = cur.fetchone()[0]
        candles = [
            {"d": r[0].isoformat(), "o": _f(r[1]) or _f(r[4]), "h": _f(r[2]) or _f(r[4]),
             "l": _f(r[3]) or _f(r[4]), "c": _f(r[4]), "v": r[5]}
            for r in rows if r[4] is not None
        ]
        s = {"db_name": db_name, "dates": [r[0] for r in rows if r[4] is not None],
             "closes": [float(r[4]) for r in rows if r[4] is not None]}
        q = _quote(sym, s)
        closes = s["closes"]
        vol20 = None
        if len(closes) > 21:
            import statistics
            rets = [closes[i] / closes[i - 1] - 1 for i in range(len(closes) - 20, len(closes))]
            vol20 = round(statistics.stdev(rets) * (252 ** 0.5) * 100, 2)
        q.update({"constituents": n_const, "sub_type": sub_type, "volatility_20d_pct": vol20,
                  "has_volume": any(c["v"] for c in candles[-60:])})
        q.pop("spark", None)
        return {"quote": q, "candles": candles}
    finally:
        conn.close()


def _latest_market_analysis(cur) -> Optional[Dict[str, Any]]:
    cur.execute(
        """
        SELECT analysis_id, data_as_of, analysis_timestamp, structured_output
        FROM agent_analyses
        WHERE agent_type = 'MARKET_INTELLIGENCE' AND entity_type = 'MARKET' AND status = 'COMPLETED'
        ORDER BY data_as_of DESC, analysis_timestamp DESC LIMIT 1
        """
    )
    r = cur.fetchone()
    if r is None:
        return None
    out = r[3] or {}
    reg = out.get("market_regime", {})
    syn = out.get("synthesis", {})
    return {
        "analysis_id": r[0], "data_as_of": r[1], "analysed_at": r[2],
        "regime_name": reg.get("regime_name"),
        "overall_market_health": reg.get("overall_market_health"),
        "trend_score": reg.get("trend_score"), "breadth_score": reg.get("breadth_score"),
        "volatility_score": reg.get("volatility_score"), "macro_stress_score": reg.get("macro_stress_score"),
        "regime_confidence": reg.get("regime_confidence"),
        "summary": reg.get("regime_characteristics_summary"),
        "headline": syn.get("headline_verdict"),
        "posture": syn.get("primary_regime_bias"),
        "leaders": syn.get("current_leaders", []), "emerging": syn.get("emerging_leaders", []),
        "vulnerable": syn.get("vulnerable_sectors", []),
        "watchpoints": syn.get("key_cross_asset_watchpoints", []),
        "invalidation": syn.get("regime_invalidation_triggers", []),
        "sector_rotation": [
            {k: s.get(k) for k in ("sector_symbol", "sector_name", "quadrant", "category", "current_rank",
                                   "rank_change", "leadership_score", "relative_strength_ratio")}
            for s in out.get("sector_rotation", [])
        ],
    }


def _stock_breadth(cur) -> Dict[str, Any]:
    cur.execute("SELECT MAX(candle_datetime) FROM price_history_clean WHERE timeframe = '1d'")
    last_ts = cur.fetchone()[0]
    if last_ts is None:
        return {"available": False}
    cur.execute(
        """
        WITH w AS (
            SELECT company_id, candle_datetime, close_price,
                   LAG(close_price) OVER (PARTITION BY company_id ORDER BY candle_datetime) AS prev,
                   AVG(close_price) OVER (PARTITION BY company_id ORDER BY candle_datetime ROWS 49 PRECEDING) AS sma50,
                   AVG(close_price) OVER (PARTITION BY company_id ORDER BY candle_datetime ROWS 199 PRECEDING) AS sma200,
                   COUNT(*) OVER (PARTITION BY company_id ORDER BY candle_datetime ROWS 199 PRECEDING) AS n200,
                   MAX(high_price) OVER (PARTITION BY company_id ORDER BY candle_datetime ROWS 251 PRECEDING) AS hi52,
                   MIN(low_price) OVER (PARTITION BY company_id ORDER BY candle_datetime ROWS 251 PRECEDING) AS lo52
            FROM price_history_clean
            WHERE timeframe = '1d' AND candle_datetime > %s - INTERVAL '420 days'
        )
        SELECT
            COUNT(*) FILTER (WHERE close_price > prev),
            COUNT(*) FILTER (WHERE close_price < prev),
            COUNT(*) FILTER (WHERE close_price = prev),
            COUNT(*) FILTER (WHERE close_price > sma50),
            COUNT(*) FILTER (WHERE n200 >= 200 AND close_price > sma200),
            COUNT(*) FILTER (WHERE n200 >= 200),
            COUNT(*) FILTER (WHERE high_price_hit),
            COUNT(*) FILTER (WHERE low_price_hit),
            COUNT(*)
        FROM (
            SELECT w.*, (close_price >= hi52 * 0.999) AS high_price_hit, (close_price <= lo52 * 1.001) AS low_price_hit
            FROM w WHERE candle_datetime = %s
        ) t
        """,
        (last_ts, last_ts),
    )
    adv, dec, unch, a50, a200, n200, hi, lo, total = cur.fetchone()
    return {
        "available": True,
        "as_of": last_ts.date() if hasattr(last_ts, "date") else last_ts,
        "universe": total, "advances": adv, "declines": dec, "unchanged": unch,
        "pct_above_sma50": round(100 * a50 / total, 1) if total else None,
        "pct_above_sma200": round(100 * a200 / n200, 1) if n200 else None,
        "new_52w_highs": hi, "new_52w_lows": lo,
    }


def _news_sentiment(cur, days: int = 7) -> Dict[str, Any]:
    cur.execute("SELECT MAX(published_at) FROM news_items WHERE published_at <= NOW()")
    last = cur.fetchone()[0]
    if last is None:
        return {"available": False}
    cur.execute(
        """
        SELECT (n.source = 'nse_announcement') AS filing, s.label, COUNT(*), AVG(s.sentiment)
        FROM news_items n JOIN news_item_scores s ON s.news_id = n.news_id AND s.method = 'lexicon_v1'
        WHERE n.published_at > %s - make_interval(days => %s) AND n.published_at <= NOW()
        GROUP BY 1, 2
        """,
        (last, days),
    )
    groups: Dict[str, Dict[str, Any]] = {
        "headlines": {"positive": 0, "negative": 0, "neutral": 0, "total": 0, "_sum": 0.0},
        "filings": {"positive": 0, "negative": 0, "neutral": 0, "total": 0, "_sum": 0.0},
    }
    for filing, label, n, avg in cur.fetchall():
        g = groups["filings" if filing else "headlines"]
        key = (label or "neutral").lower()
        g[key if key in g else "neutral"] += n
        g["total"] += n
        g["_sum"] += float(avg or 0) * n
    for g in groups.values():
        g["mean"] = round(g.pop("_sum") / g["total"], 3) if g["total"] else None
    return {"available": True, "window_days": days, "latest_item": last, "method": "lexicon_v1", **groups}


@router.get("/market-overview", summary="Regime, breadth, volatility and news tone in one call")
def market_overview():
    conn = get_connection()
    try:
        cur = conn.cursor()
        series = _index_series(cur)
        quotes = {s: _quote(s, v) for s, v in series.items()}
        sect = [q for q in quotes.values() if q["group"] in ("sector", "thematic") and q["available"]]
        idx_as_of = max((q["as_of"] for q in sect), default=None)
        # Indices with a recent hole would distort breadth, so they are left out and counted.
        sect_today = [q for q in sect if q["as_of"] == idx_as_of and not q["gap"]]
        gapped = [q["name"] for q in sect if q["gap"]]

        def share(pred):
            vals = [pred(q) for q in sect_today]
            vals = [v for v in vals if v is not None]
            return round(100 * sum(vals) / len(vals), 1) if vals else None

        index_breadth = {
            "as_of": idx_as_of, "count": len(sect_today), "excluded_for_gaps": gapped,
            "pct_up_today": share(lambda q: None if q["change_pct"] is None else q["change_pct"] > 0),
            "pct_above_ema50": share(lambda q: q["above_ema50"]),
            "pct_above_ema200": share(lambda q: q["above_ema200"]),
        }
        heatmap = sorted(
            [{"symbol": q["symbol"], "name": q["name"], "as_of": q["as_of"], "gap": q["gap"], **{k: q["returns"].get(k) for k in ("1D", "1W", "1M", "3M")}}
             for q in sect],
            key=lambda r: (r["1D"] is None, -(r["1D"] or 0), -(r["3M"] or 0)),
        )
        vix = quotes.get("INDVIX")
        vix_block = None
        if vix and vix.get("available"):
            closes = series["INDVIX"]["closes"][-252:]
            pctile = round(100 * sum(1 for c in closes if c <= vix["last"]) / len(closes), 1)
            vix_block = {"last": vix["last"], "change_pct": vix["change_pct"], "as_of": vix["as_of"],
                         "percentile_1y": pctile, "high_52w": vix["high_52w"], "low_52w": vix["low_52w"]}
        cross = [
            {k: quotes[s].get(k) for k in ("symbol", "name", "last", "change_pct", "as_of", "returns")}
            for s in ("GOLD", "SILVER", "CRUDEOIL", "COPPER", "USDINR") if s in quotes and quotes[s]["available"]
        ]
        return {
            "regime": _latest_market_analysis(cur),
            "index_breadth": index_breadth,
            "stock_breadth": _stock_breadth(cur),
            "volatility": vix_block,
            "sector_heatmap": heatmap,
            "cross_asset": cross,
            "news_sentiment": _news_sentiment(cur),
        }
    finally:
        conn.close()


@router.get("/news", summary="Latest news items from every stored source")
def news_feed(
    kind: str = Query("headlines", pattern="^(headlines|filings|all)$"),
    limit: int = Query(40, ge=1, le=200),
    after_id: Optional[int] = Query(None, description="Only items with a larger news_id (for polling)"),
):
    where = ["n.published_at <= NOW() + INTERVAL '5 minutes'"]
    if kind == "headlines":
        where.append("n.source <> 'nse_announcement'")
    elif kind == "filings":
        where.append("n.source = 'nse_announcement'")
    params: List[Any] = []
    if after_id is not None:
        where.append("n.news_id > %s")
        params.append(after_id)
    params.append(limit)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT n.news_id, n.source, n.publisher, n.title, n.url, n.published_at, n.fetched_at, n.category,
                   s.label, s.sentiment,
                   (SELECT array_agg(c.symbol ORDER BY nc.confidence DESC)
                      FROM news_item_companies nc JOIN companies c ON c.company_id = nc.company_id
                     WHERE nc.news_id = n.news_id) AS symbols
            FROM news_items n
            LEFT JOIN news_item_scores s ON s.news_id = n.news_id AND s.method = 'lexicon_v1'
            WHERE {' AND '.join(where)}
            ORDER BY n.published_at DESC, n.news_id DESC
            LIMIT %s
            """,
            params,
        )
        items = [
            {"id": r[0], "source": r[1], "publisher": r[2], "title": r[3], "url": r[4],
             "published_at": r[5], "fetched_at": r[6], "category": r[7],
             "sentiment_label": r[8], "sentiment": _f(r[9]), "symbols": (r[10] or [])[:4]}
            for r in cur.fetchall()
        ]
        cur.execute("SELECT MAX(news_id) FROM news_items")
        return {"items": items, "max_id": cur.fetchone()[0], "kind": kind, "auto_refresh": _feed_state()}
    finally:
        conn.close()


@router.get("/freshness", summary="Last date held for each dataset")
def freshness():
    queries = {
        "index_prices": "SELECT MAX((candle_datetime AT TIME ZONE 'Asia/Kolkata')::date) FROM index_price_history WHERE timeframe = '1d'",
        "stock_prices": "SELECT MAX((candle_datetime AT TIME ZONE 'Asia/Kolkata')::date) FROM price_history_clean WHERE timeframe = '1d'",
        "news": "SELECT MAX(published_at) FROM news_items WHERE published_at <= NOW() + INTERVAL '5 minutes'",
        "news_fetched": "SELECT MAX(fetched_at) FROM news_items",
        "fundamentals": "SELECT MAX(analysis_timestamp) FROM agent_analyses WHERE agent_type = 'FUNDAMENTAL'",
        "market_analysis": "SELECT MAX(data_as_of) FROM agent_analyses WHERE agent_type = 'MARKET_INTELLIGENCE' AND status = 'COMPLETED'",
        "companies": "SELECT COUNT(*) FROM companies",
        "news_items": "SELECT COUNT(*) FROM news_items",
        "statements": "SELECT (SELECT COUNT(*) FROM income_statement) + (SELECT COUNT(*) FROM balance_sheet) + (SELECT COUNT(*) FROM cash_flow_statement)",
        "agent_analyses": "SELECT COUNT(*) FROM agent_analyses WHERE status = 'COMPLETED'",
        "indices": "SELECT COUNT(DISTINCT index_id) FROM index_price_history",
    }
    conn = get_connection()
    try:
        cur = conn.cursor()
        out = {}
        for k, q in queries.items():
            cur.execute(q)
            out[k] = cur.fetchone()[0]
        out["server_time"] = datetime.now().astimezone()
        return out
    finally:
        conn.close()


AGENTS = [
    ("TECHNICAL", "Technical Analyst", "COMPANY"),
    ("FUNDAMENTAL", "Fundamental Analyst", "COMPANY"),
    ("NEWS", "News & Sentiment", "COMPANY"),
    ("MARKET_INTELLIGENCE", "Market Sentiment", "MARKET"),
    ("RISK_REWARD", "Risk & Reward", "COMPANY"),
    ("PORTFOLIO_CONSTRUCTION", "Portfolio Construction", "PORTFOLIO"),
    ("PORTFOLIO_REBALANCE", "Rebalancing", "PORTFOLIO"),
    ("PORTFOLIO_EVALUATION", "Portfolio Evaluation", "PORTFOLIO"),
]


@router.get("/agents", summary="Coverage and last run of every agent, plus screener universe")
def agents_summary():
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT agent_type, COUNT(*), COUNT(DISTINCT entity_id), MAX(data_as_of), MAX(analysis_timestamp)
            FROM agent_analyses WHERE status = 'COMPLETED' GROUP BY agent_type
            """
        )
        stats = {r[0]: r[1:] for r in cur.fetchall()}
        agents = []
        for key, label, entity in AGENTS:
            n, ents, as_of, ts = stats.get(key, (0, 0, None, None))
            agents.append({"agent": key, "label": label, "entity_type": entity, "analyses": n,
                           "entities": ents, "data_as_of": as_of, "last_run": ts})
        cur.execute("SELECT COUNT(DISTINCT company_id) FROM technical_features")
        tech = cur.fetchone()[0]
        cur.execute("SELECT COUNT(DISTINCT company_id) FROM fundamental_features")
        fund = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*), COUNT(DISTINCT sector_id) FROM companies")
        companies, sectors = cur.fetchone()
        return {"agents": agents, "screener": {"companies": companies, "sectors": sectors,
                                               "with_technical_features": tech, "with_fundamental_features": fund}}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# background news feed refresher (Economic Times + Moneycontrol RSS)
# ---------------------------------------------------------------------------

_FEED_LOCK = threading.Lock()
_FEED: Dict[str, Any] = {"enabled": False, "interval_minutes": 10, "last_run": None, "last_result": None,
                         "running": False}
_FEED_THREAD: Optional[threading.Thread] = None
_FEED_WAKE = threading.Event()


def _feed_state() -> Dict[str, Any]:
    with _FEED_LOCK:
        return {k: _FEED[k] for k in ("enabled", "interval_minutes", "last_run", "last_result", "running")}


def refresh_feeds_once() -> Dict[str, Any]:
    from backend.agents.news.news_hub import NewsHub

    with _FEED_LOCK:
        _FEED["running"] = True
    conn = get_connection()
    try:
        res = NewsHub(conn).refresh_market_feeds()
    except Exception as ex:  # network failures must not kill the loop
        log.warning("news feed refresh failed: %s", ex)
        res = {"error": str(ex)}
    finally:
        conn.close()
        with _FEED_LOCK:
            _FEED.update(running=False, last_run=datetime.now().astimezone(), last_result=res)
    return res


def _feed_loop():
    while True:
        with _FEED_LOCK:
            enabled, interval = _FEED["enabled"], _FEED["interval_minutes"]
            last = _FEED["last_run"]
        due = last is None or (datetime.now().astimezone() - last).total_seconds() >= interval * 60
        if enabled and due:
            refresh_feeds_once()
        _FEED_WAKE.wait(timeout=30)
        _FEED_WAKE.clear()


def start_feed_refresher(enabled: bool, interval_minutes: int = 10):
    global _FEED_THREAD
    with _FEED_LOCK:
        _FEED.update(enabled=enabled, interval_minutes=interval_minutes)
    if _FEED_THREAD is None:
        _FEED_THREAD = threading.Thread(target=_feed_loop, name="news-feed-refresher", daemon=True)
        _FEED_THREAD.start()


class FeedSettings(BaseModel):
    enabled: bool
    interval_minutes: int = Field(10, ge=2, le=240)


@router.get("/news/auto-refresh", summary="State of the background news feed refresher")
def get_feed_settings():
    return _feed_state()


@router.post("/news/auto-refresh", summary="Turn the background news feed refresher on or off")
def set_feed_settings(s: FeedSettings):
    start_feed_refresher(s.enabled, s.interval_minutes)
    _FEED_WAKE.set()
    return _feed_state()


@router.post("/news/refresh-now", summary="Fetch the RSS feeds once, now")
def refresh_now():
    with _FEED_LOCK:
        if _FEED["running"]:
            return {"status": "already_running", "state": dict(_FEED)}
    return {"status": "done", "result": refresh_feeds_once(), "state": _feed_state()}


@router.get("/stock-tape", summary="Last close and daily change for an index's constituent stocks")
def stock_tape(index: str = Query("NIF50"), limit: int = Query(60, ge=1, le=500)):
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            WITH members AS (
                SELECT c.company_id, c.symbol, c.company_name
                FROM index_constituents ic
                JOIN market_indexes i ON i.index_id = ic.index_id
                JOIN companies c ON c.company_id = ic.company_id
                WHERE i.index_symbol = %s AND ic.effective_to IS NULL
            ),
            last2 AS (
                SELECT m.symbol, m.company_name, p.candle_datetime, p.close_price,
                       ROW_NUMBER() OVER (PARTITION BY m.company_id ORDER BY p.candle_datetime DESC) AS rn
                FROM members m
                JOIN price_history_clean p ON p.company_id = m.company_id AND p.timeframe = '1d'
                WHERE p.candle_datetime > (SELECT MAX(candle_datetime) FROM price_history_clean) - INTERVAL '20 days'
            )
            SELECT a.symbol, a.company_name, (a.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date,
                   a.close_price, b.close_price, (b.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date
            FROM last2 a LEFT JOIN last2 b ON b.symbol = a.symbol AND b.rn = 2
            WHERE a.rn = 1
            ORDER BY a.symbol
            LIMIT %s
            """,
            (index.upper(), limit),
        )
        rows = []
        for sym, name, d, c, pc, pd in cur.fetchall():
            gap = pd is not None and (d - pd).days > GAP_DAYS
            rows.append({"symbol": sym, "name": name, "as_of": d, "last": _f(c),
                         "change_pct": None if gap else _pct(_f(c), _f(pc))})
        as_of = max((r["as_of"] for r in rows), default=None)
        return {"index": index.upper(), "as_of": as_of, "items": [r for r in rows if r["as_of"] == as_of]}
    finally:
        conn.close()
