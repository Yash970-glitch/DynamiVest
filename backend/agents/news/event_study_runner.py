"""
Runs and summarises news event studies over the unified news store.

For each company, every story cluster (one representative item, the earliest)
gets market-model abnormal returns against NIFTY 500. Summaries group by event
type, sentiment label and source, and answer "how do prices react to this kind
of news?" with n, mean/median CAR, t-stat and share positive.

Point-in-time: summaries for a given as_of only use events whose 20-session
window had closed (event day at least 30 calendar days before as_of).
"""

import logging
from datetime import date, timedelta
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from backend.analytics.market_model import WINDOWS, event_returns, summarise

logger = logging.getLogger(__name__)
BENCHMARK = "NIF500"
LEXICON = "lexicon_v1"


def _closes(cur, sql: str, params) -> pd.Series:
    cur.execute(sql, params)
    rows = cur.fetchall()
    if not rows:
        return pd.Series(dtype=float)
    s = pd.Series([float(r[1]) for r in rows], index=pd.to_datetime([r[0] for r in rows]))
    return s[~s.index.duplicated(keep="last")].sort_index()


def stock_closes(cur, company_id: int) -> pd.Series:
    return _closes(cur, """
        SELECT (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date, close_price FROM price_history_clean
        WHERE company_id = %s AND timeframe = '1d' ORDER BY 1""", (company_id,))


def index_closes(cur, symbol: str = BENCHMARK) -> pd.Series:
    return _closes(cur, """
        SELECT (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date, p.close_price
        FROM index_price_history p JOIN market_indexes i ON i.index_id = p.index_id
        WHERE i.index_symbol = %s ORDER BY 1""", (symbol,))


def run_for_company(conn, company_id: int, index: Optional[pd.Series] = None, recompute: bool = False) -> int:
    cur = conn.cursor()
    try:
        stock = stock_closes(cur, company_id)
        index = index if index is not None else index_closes(cur)
        if stock.empty or index.empty:
            return 0
        cur.execute(
            f"""
            SELECT DISTINCT ON (COALESCE(n.cluster_id, n.news_id)) n.news_id, n.published_at
            FROM news_items n JOIN news_item_companies l ON l.news_id = n.news_id
            WHERE l.company_id = %s
              {'' if recompute else 'AND NOT EXISTS (SELECT 1 FROM news_event_returns r WHERE r.news_id = n.news_id AND r.company_id = l.company_id)'}
            ORDER BY COALESCE(n.cluster_id, n.news_id), n.published_at
            """,
            (company_id,),
        )
        events = cur.fetchall()
        n = 0
        for news_id, published in events:
            res = event_returns(stock, index, published)
            if res is None:
                continue
            c = res.cars
            cur.execute(
                """
                INSERT INTO news_event_returns (news_id, company_id, event_day, benchmark, beta, sigma,
                    car_pre_5, car_0, car_0_1, car_0_5, car_0_20)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (news_id, company_id) DO UPDATE SET
                    event_day = EXCLUDED.event_day, beta = EXCLUDED.beta, sigma = EXCLUDED.sigma,
                    car_pre_5 = EXCLUDED.car_pre_5, car_0 = EXCLUDED.car_0, car_0_1 = EXCLUDED.car_0_1,
                    car_0_5 = EXCLUDED.car_0_5, car_0_20 = EXCLUDED.car_0_20, computed_at = CURRENT_TIMESTAMP
                """,
                (news_id, company_id, res.event_day, BENCHMARK, res.beta, res.sigma,
                 c["car_pre_5"], c["car_0"], c["car_0_1"], c["car_0_5"], c["car_0_20"]),
            )
            n += 1
        conn.commit()
        return n
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def run_all(conn) -> int:
    cur = conn.cursor()
    cur.execute("SELECT DISTINCT company_id FROM news_item_companies")
    ids = [r[0] for r in cur.fetchall()]
    index = index_closes(cur)
    cur.close()
    total = 0
    for cid in ids:
        try:
            total += run_for_company(conn, cid, index=index)
        except Exception as ex:
            logger.warning("Event study failed for company %s: %s", cid, ex)
    return total


def load_event_frame(conn, as_of: Optional[date] = None, company_id: Optional[int] = None) -> pd.DataFrame:
    sql = f"""
        SELECT r.news_id, r.company_id, c.symbol, r.event_day, n.source, n.title, n.category,
               s.sentiment, s.label, s.event_type, r.beta, r.sigma,
               r.car_pre_5, r.car_0, r.car_0_1, r.car_0_5, r.car_0_20
        FROM news_event_returns r
        JOIN news_items n ON n.news_id = r.news_id
        JOIN companies c ON c.company_id = r.company_id
        LEFT JOIN news_item_scores s ON s.news_id = r.news_id AND s.method = '{LEXICON}'
        WHERE TRUE
    """
    params: list = []
    if as_of is not None:
        sql += " AND r.event_day <= %s"
        params.append(as_of - timedelta(days=30))
    if company_id is not None:
        sql += " AND r.company_id = %s"
        params.append(company_id)
    cur = conn.cursor()
    cur.execute(sql, params)
    cols = [d[0] for d in cur.description]
    df = pd.DataFrame(cur.fetchall(), columns=cols)
    cur.close()
    for c in ["sentiment", "beta", "sigma", *WINDOWS.keys()]:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def summarise_frame(df: pd.DataFrame, by: str, min_n: int = 10) -> List[Dict]:
    """
    One observation per company, session and group: several filings on the
    same day share one price reaction and must not be counted as independent.
    """
    out = []
    if df.empty:
        return out
    df = df.dropna(subset=[by]).drop_duplicates(["company_id", "event_day", by])
    for key, g in df.groupby(by):
        if len(g) < min_n:
            continue
        row = {"group": key, "n": int(len(g))}
        for w in WINDOWS:
            row[w] = summarise(g[w].tolist())
        out.append(row)
    return sorted(out, key=lambda r: -r["n"])


def sentiment_validation(df: pd.DataFrame) -> Dict:
    """Does lexicon sentiment line up with the abnormal return on days 0-1?"""
    d = df.dropna(subset=["sentiment", "car_0_1"])
    d = d[d["label"] != "neutral"]
    # Net sentiment per company-day, so same-day items are one observation
    d = d.groupby(["company_id", "event_day"], as_index=False).agg(sentiment=("sentiment", "mean"), car_0_1=("car_0_1", "first"))
    d = d[d["sentiment"].abs() > 0.15]
    if len(d) < 20:
        return {"n": int(len(d)), "note": "Too few scored, non-neutral events"}
    agree = float((np.sign(d["sentiment"]) == np.sign(d["car_0_1"])).mean())
    rank_corr = float(pd.Series(d["sentiment"]).rank().corr(pd.Series(d["car_0_1"]).rank()))
    return {"n": int(len(d)), "direction_agreement": round(agree, 3), "spearman": round(rank_corr, 3),
            "interpretation": "Sentiment carries information about the price reaction" if agree > 0.55 and rank_corr > 0.05
            else "Sentiment does not reliably predict the price reaction"}


def study_report(conn, as_of: Optional[date] = None, company_id: Optional[int] = None) -> Dict:
    df = load_event_frame(conn, as_of=as_of)
    report = {
        "as_of": str(as_of) if as_of else None,
        "benchmark": BENCHMARK,
        "events": int(len(df)),
        "method": "Market model on [-260,-21] sessions; CAR windows " + ", ".join(f"{k}={v}" for k, v in WINDOWS.items()),
        "by_event_type": summarise_frame(df, "event_type"),
        "by_sentiment": summarise_frame(df, "label"),
        "by_source": summarise_frame(df, "source"),
        "sentiment_validation": sentiment_validation(df),
    }
    if company_id is not None:
        cdf = df[df["company_id"] == company_id]
        report["company"] = {
            "events": int(len(cdf)),
            "by_event_type": summarise_frame(cdf, "event_type", min_n=3),
            "recent": [
                {"news_id": int(r.news_id), "event_day": str(r.event_day), "title": r.title, "source": r.source,
                 "event_type": r.event_type, "sentiment": None if pd.isna(r.sentiment) else round(float(r.sentiment), 3),
                 "car_0_1_pct": None if pd.isna(r.car_0_1) else round(float(r.car_0_1) * 100, 2),
                 "car_0_5_pct": None if pd.isna(r.car_0_5) else round(float(r.car_0_5) * 100, 2)}
                for r in cdf.sort_values("event_day", ascending=False).head(15).itertuples()
            ],
        }
    return report
