"""
News & Sentiment workspace endpoints: decision-oriented stored News agent analyses,
actionable catalyst feed (filtering out routine noise), deduplicated multi-source
sentiment with rationale, relative behaviour vs NIFTY 50, and abnormal-return event studies.
"""

import threading
import time
from datetime import timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query

from backend.analytics.market_model import relative_behaviour
from backend.agents.common.symbol_resolver import resolve_company
from backend.agents.news.event_study_runner import index_closes, load_event_frame, stock_closes, study_report, summarise_frame
from backend.agents.news.news_hub import NewsHub
from backend.api.routes.insights import _clean
from backend.database.connection import get_connection

router = APIRouter(prefix="/news-hub", tags=["News & Sentiment Hub"])

_STUDY_CACHE: Dict[str, Any] = {"t": 0.0, "data": None}
_STUDY_LOCK = threading.Lock()


def _cached_study(conn) -> Dict[str, Any]:
    with _STUDY_LOCK:
        if _STUDY_CACHE["data"] is not None and time.time() - _STUDY_CACHE["t"] < 600:
            return _STUDY_CACHE["data"]
        data = study_report(conn)
        _STUDY_CACHE.update(t=time.time(), data=data)
        return data


def _alignment_note(impact: Optional[float], ret1d: Optional[float], ret5d: Optional[float]) -> str:
    move = ret1d if ret1d is not None else ret5d
    if impact is None or move is None:
        return "unknown"
    if abs(impact) < 10:
        return "neutral"
    if (impact > 0 and move > 0.005) or (impact < 0 and move < -0.005):
        return "aligned"
    if (impact > 0 and move < -0.005) or (impact < 0 and move > 0.005):
        return "divergent"
    return "muted"


@router.get("/overview", summary="Decision-ready News & Sentiment overview, actionable catalysts, and event study")
def news_overview(days: int = Query(30, ge=1, le=365)):
    conn = get_connection()
    try:
        cur = conn.cursor()

        # 1. Latest stored NEWS agent output per company + latest 1D/5D price moves
        cur.execute(
            """
            SELECT DISTINCT ON (a.entity_id)
                   a.entity_id, c.company_id, c.company_name, s.sector_name, a.data_as_of, a.analysis_timestamp,
                   a.confidence_score, a.structured_output
            FROM agent_analyses a
            LEFT JOIN companies c ON UPPER(c.symbol) = UPPER(a.entity_id)
            LEFT JOIN sectors s ON s.sector_id = c.sector_id
            WHERE a.agent_type = 'NEWS' AND a.status = 'COMPLETED'
            ORDER BY a.entity_id, a.data_as_of DESC, a.analysis_timestamp DESC
            """
        )
        raw_cov = cur.fetchall()
        cids = [r[1] for r in raw_cov if r[1] is not None]
        px_moves: Dict[int, Dict[str, Any]] = {}
        if cids:
            cur.execute(
                """
                SELECT company_id, close_price,
                       LAG(close_price, 1) OVER (PARTITION BY company_id ORDER BY candle_datetime) AS p1,
                       LAG(close_price, 5) OVER (PARTITION BY company_id ORDER BY candle_datetime) AS p5,
                       (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date AS d,
                       ROW_NUMBER() OVER (PARTITION BY company_id ORDER BY candle_datetime DESC) AS rn
                FROM price_history_clean
                WHERE company_id = ANY(%s) AND timeframe = '1d'
                  AND candle_datetime > (SELECT MAX(candle_datetime) FROM price_history_clean) - INTERVAL '25 days'
                """,
                (cids,),
            )
            for cid, c0, p1, p5, d, rn in cur.fetchall():
                if rn == 1 and c0:
                    px_moves[cid] = {
                        "close": float(c0),
                        "date": d,
                        "ret_1d": (float(c0) / float(p1) - 1.0) if p1 else None,
                        "ret_5d": (float(c0) / float(p5) - 1.0) if p5 else None,
                    }

        covered = []
        for sym, cid, cname, sec, as_of, ts, conf, out in raw_cov:
            out = out or {}
            ms = out.get("multi_source_sentiment") or {}
            reasons = out.get("impact_reasons") or []
            top_stories = ms.get("top_stories") or []
            top_story = top_stories[0] if top_stories else {}
            pm = px_moves.get(cid, {})
            ret1d = out.get("recent_price_move_1d") if out.get("recent_price_move_1d") is not None else pm.get("ret_1d")
            ret5d = pm.get("ret_5d")
            impact = out.get("net_financial_impact_score")
            covered.append({
                "symbol": sym,
                "company_name": out.get("company_name") or cname,
                "sector": sec,
                "data_as_of": as_of,
                "analysis_timestamp": ts,
                "article_count": out.get("article_count", 0),
                "average_article_sentiment": out.get("average_article_sentiment"),
                "net_financial_impact_score": impact,
                "dominant_direction": out.get("dominant_direction"),
                "confidence": out.get("confidence") if out.get("confidence") is not None else (float(conf) if conf is not None else None),
                "catalyst_count": len(out.get("catalyst_events") or []),
                "catalyst_summary": out.get("catalyst_summary"),
                "top_driver": (reasons[0] if reasons else None) or top_story.get("title"),
                "top_rationale": top_story.get("rationale"),
                "top_event_type": top_story.get("event_type"),
                "by_event_type": ms.get("by_event_type") or {},
                "multi_source_stories": ms.get("stories"),
                "multi_source_score": ms.get("score"),
                "multi_source_label": ms.get("label"),
                "ret_1d_pct": round(ret1d * 100, 2) if ret1d is not None else None,
                "ret_5d_pct": round(ret5d * 100, 2) if ret5d is not None else None,
                "price_alignment": _alignment_note(impact, ret1d, ret5d),
            })
        covered.sort(key=lambda r: (abs(r.get("net_financial_impact_score") or 0), r.get("multi_source_stories") or r.get("article_count") or 0), reverse=True)

        # 2. News store window stats
        cur.execute("SELECT MAX(published_at) FROM news_items WHERE published_at <= NOW() + INTERVAL '5 minutes'")
        latest_pub = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM news_items")
        total_items = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM news_event_returns")
        total_event_returns = cur.fetchone()[0]

        by_source: List[Dict[str, Any]] = []
        by_event_type: List[Dict[str, Any]] = []
        daily_tone: List[Dict[str, Any]] = []
        top_companies: List[Dict[str, Any]] = []
        actionable_feed: List[Dict[str, Any]] = []

        if latest_pub is not None:
            cutoff = latest_pub - timedelta(days=days)
            cur.execute(
                """
                SELECT n.source, COUNT(*),
                       COUNT(*) FILTER (WHERE s.label = 'positive'),
                       COUNT(*) FILTER (WHERE s.label = 'negative'),
                       COUNT(*) FILTER (WHERE s.label = 'neutral'),
                       AVG(s.sentiment)
                FROM news_items n
                LEFT JOIN news_item_scores s ON s.news_id = n.news_id AND s.method = 'lexicon_v1'
                WHERE n.published_at BETWEEN %s AND %s
                GROUP BY 1 ORDER BY 2 DESC
                """,
                (cutoff, latest_pub),
            )
            for src, cnt, pos, neg, neu, avg in cur.fetchall():
                by_source.append({
                    "source": src, "count": cnt, "positive": pos, "negative": neg, "neutral": neu,
                    "mean_sentiment": round(float(avg), 3) if avg is not None else None,
                })

            cur.execute(
                """
                SELECT COALESCE(s.event_type, 'general'), COUNT(*), AVG(s.sentiment),
                       COUNT(*) FILTER (WHERE s.label = 'positive'),
                       COUNT(*) FILTER (WHERE s.label = 'negative')
                FROM news_items n
                JOIN news_item_scores s ON s.news_id = n.news_id AND s.method = 'lexicon_v1'
                WHERE n.published_at BETWEEN %s AND %s
                GROUP BY 1 ORDER BY 2 DESC LIMIT 14
                """,
                (cutoff, latest_pub),
            )
            for et, cnt, avg, pos, neg in cur.fetchall():
                by_event_type.append({
                    "event_type": et, "count": cnt, "positive": pos, "negative": neg,
                    "mean_sentiment": round(float(avg), 3) if avg is not None else None,
                })

            cur.execute(
                """
                SELECT (n.published_at AT TIME ZONE 'Asia/Kolkata')::date AS d,
                       COUNT(*), AVG(s.sentiment),
                       COUNT(*) FILTER (WHERE s.label = 'positive'),
                       COUNT(*) FILTER (WHERE s.label = 'negative')
                FROM news_items n
                LEFT JOIN news_item_scores s ON s.news_id = n.news_id AND s.method = 'lexicon_v1'
                WHERE n.published_at BETWEEN %s AND %s
                GROUP BY 1 ORDER BY 1
                """,
                (cutoff, latest_pub),
            )
            for d, cnt, avg, pos, neg in cur.fetchall():
                daily_tone.append({
                    "date": d, "count": cnt, "positive": pos, "negative": neg,
                    "mean_sentiment": round(float(avg), 3) if avg is not None else None,
                })

            # Actionable feed: exclude routine meeting disclosures & zero-sentiment general chatter
            cur.execute(
                """
                SELECT DISTINCT ON (COALESCE(n.cluster_id, n.news_id))
                       n.news_id, c.symbol, c.company_name, n.source, n.title, n.url, n.published_at,
                       s.sentiment, s.label, s.event_type, s.rationale
                FROM news_items n
                JOIN news_item_scores s ON s.news_id = n.news_id AND s.method = 'lexicon_v1'
                LEFT JOIN news_item_companies nc ON nc.news_id = n.news_id
                LEFT JOIN companies c ON c.company_id = nc.company_id
                WHERE n.published_at BETWEEN %s AND %s
                  AND COALESCE(s.event_type, 'general') <> 'meeting_disclosure'
                  AND (COALESCE(s.event_type, 'general') <> 'general' OR ABS(COALESCE(s.sentiment, 0)) >= 0.25)
                ORDER BY COALESCE(n.cluster_id, n.news_id), n.published_at DESC
                LIMIT 200
                """,
                (cutoff, latest_pub),
            )
            feed_rows = cur.fetchall()
            feed_rows.sort(key=lambda r: r[6], reverse=True)
            for nid, sym, cname, src, title, url, pub, sent, lbl, et, rat in feed_rows[:50]:
                actionable_feed.append({
                    "news_id": nid, "symbol": sym, "company_name": cname, "source": src,
                    "title": title, "url": url, "published_at": pub,
                    "sentiment": round(float(sent), 3) if sent is not None else None,
                    "label": lbl, "event_type": et, "rationale": rat,
                })

            # Top companies with actionable catalysts (excluding routine meeting disclosures)
            cur.execute(
                """
                SELECT c.symbol, c.company_name, sec.sector_name,
                       COUNT(DISTINCT COALESCE(n.cluster_id, n.news_id)) AS stories,
                       AVG(s.sentiment) AS mean_sent,
                       COUNT(*) FILTER (WHERE s.label = 'positive') AS pos,
                       COUNT(*) FILTER (WHERE s.label = 'negative') AS neg,
                       MAX(n.published_at) AS last_pub,
                       COUNT(*) FILTER (WHERE s.event_type IN ('earnings','order_win','m_and_a','rating_change','regulatory','credit_rating','capital_raise','guidance')) AS catalysts
                FROM news_item_companies nc
                JOIN news_items n ON n.news_id = nc.news_id
                JOIN companies c ON c.company_id = nc.company_id
                LEFT JOIN sectors sec ON sec.sector_id = c.sector_id
                JOIN news_item_scores s ON s.news_id = n.news_id AND s.method = 'lexicon_v1'
                WHERE n.published_at BETWEEN %s AND %s
                  AND COALESCE(s.event_type, 'general') <> 'meeting_disclosure'
                GROUP BY c.symbol, c.company_name, sec.sector_name
                HAVING COUNT(*) FILTER (WHERE s.label IN ('positive', 'negative')) > 0
                    OR COUNT(*) FILTER (WHERE s.event_type <> 'general') > 0
                ORDER BY catalysts DESC, stories DESC
                LIMIT 25
                """,
                (cutoff, latest_pub),
            )
            for sym, cname, sec, stories, avg, pos, neg, lpub, cats in cur.fetchall():
                top_companies.append({
                    "symbol": sym, "company_name": cname, "sector": sec,
                    "items": stories, "positive": pos, "negative": neg, "catalysts": cats,
                    "mean_sentiment": round(float(avg), 3) if avg is not None else None,
                    "latest_at": lpub,
                })

        # 3. Stored structured catalyst events (news_events)
        cur.execute(
            """
            SELECT symbol, event_category, catalyst_type, headline, entity_sentiment_score,
                   importance_score, expected_impact, expected_horizon,
                   observed_return_1d, observed_return_5d, observed_return_20d, created_at
            FROM news_events
            ORDER BY importance_score DESC NULLS LAST, created_at DESC
            LIMIT 25
            """
        )
        catalysts = [
            {
                "symbol": r[0], "category": r[1], "catalyst_type": r[2], "headline": r[3],
                "sentiment": float(r[4]) if r[4] is not None else None,
                "importance": r[5], "expected_impact": r[6], "horizon": r[7],
                "ret_1d": float(r[8]) if r[8] is not None else None,
                "ret_5d": float(r[9]) if r[9] is not None else None,
                "ret_20d": float(r[10]) if r[10] is not None else None,
                "created_at": r[11],
            }
            for r in cur.fetchall()
        ]

        study = _cached_study(conn)

        return _clean({
            "window_days": days,
            "latest_published_at": latest_pub,
            "totals": {
                "news_items": total_items,
                "event_returns": total_event_returns,
                "agent_companies": len(covered),
            },
            "covered_companies": covered,
            "actionable_feed": actionable_feed,
            "by_source": by_source,
            "by_event_type": by_event_type,
            "daily_tone": daily_tone,
            "top_companies": top_companies,
            "catalysts": catalysts,
            "event_study": study,
        })
    finally:
        conn.close()


@router.get("/company/{symbol}", summary="Decision-ready News & Sentiment dossier for one company from Postgres")
def news_company(symbol: str, limit: int = Query(100, ge=10, le=200)):
    conn = get_connection()
    try:
        c = resolve_company(conn, symbol)
        if c is None:
            raise HTTPException(status_code=404, detail=f"Unknown company '{symbol}'")
        cur = conn.cursor()

        # Latest stored NEWS agent analysis
        cur.execute(
            """
            SELECT analysis_id, data_as_of, analysis_timestamp, confidence_score, structured_output
            FROM agent_analyses
            WHERE agent_type = 'NEWS' AND UPPER(entity_id) = UPPER(%s) AND status = 'COMPLETED'
            ORDER BY data_as_of DESC, analysis_timestamp DESC
            LIMIT 1
            """,
            (c.symbol,),
        )
        row = cur.fetchone()
        agent = None
        if row:
            agent = {
                "analysis_id": row[0], "data_as_of": row[1], "analysis_timestamp": row[2],
                "confidence": float(row[3]) if row[3] is not None else None,
                "output": row[4] or {},
            }

        # Compute fresh DB-only multi-source sentiment & relative behaviour if missing in snapshot
        live_ms = NewsHub(conn).company_sentiment(c.company_id, days=30)
        stock_s = stock_closes(cur, c.company_id)
        idx_s = index_closes(cur, "NIF50")
        rel_beh = (agent["output"].get("relative_behaviour") if agent else None) or {}
        if not rel_beh and not stock_s.empty and not idx_s.empty:
            rel_beh = {"NIFTY 50": relative_behaviour(stock_s, idx_s, "NIFTY 50")}

        price_context = None
        if len(stock_s) >= 2:
            last_c = float(stock_s.iloc[-1])
            price_context = {
                "last_close": round(last_c, 2),
                "as_of": stock_s.index[-1].date(),
                "ret_1d_pct": round((last_c / float(stock_s.iloc[-2]) - 1) * 100, 2),
                "ret_5d_pct": round((last_c / float(stock_s.iloc[-6]) - 1) * 100, 2) if len(stock_s) >= 6 else None,
                "ret_20d_pct": round((last_c / float(stock_s.iloc[-21]) - 1) * 100, 2) if len(stock_s) >= 21 else None,
            }

        # Stored news items linked to this company (including rationale!)
        cur.execute(
            """
            SELECT n.news_id, n.source, n.publisher, n.title, n.url, n.published_at, n.category,
                   s.sentiment, s.label, s.event_type, s.rationale, nc.match_method, nc.confidence
            FROM news_item_companies nc
            JOIN news_items n ON n.news_id = nc.news_id
            LEFT JOIN news_item_scores s ON s.news_id = n.news_id AND s.method = 'lexicon_v1'
            WHERE nc.company_id = %s
            ORDER BY n.published_at DESC
            LIMIT %s
            """,
            (c.company_id, limit),
        )
        items = [
            {
                "news_id": r[0], "source": r[1], "publisher": r[2], "title": r[3], "url": r[4],
                "published_at": r[5], "category": r[6],
                "sentiment": float(r[7]) if r[7] is not None else None,
                "sentiment_label": r[8], "event_type": r[9], "rationale": r[10],
                "match_method": r[11], "match_confidence": float(r[12]) if r[12] is not None else None,
            }
            for r in cur.fetchall()
        ]

        # Source & event-type summaries across ALL stored items for this company
        cur.execute(
            """
            SELECT n.source, COUNT(*), AVG(s.sentiment),
                   COUNT(*) FILTER (WHERE s.label = 'positive'),
                   COUNT(*) FILTER (WHERE s.label = 'negative'),
                   COUNT(*) FILTER (WHERE s.label = 'neutral')
            FROM news_item_companies nc
            JOIN news_items n ON n.news_id = nc.news_id
            LEFT JOIN news_item_scores s ON s.news_id = n.news_id AND s.method = 'lexicon_v1'
            WHERE nc.company_id = %s
            GROUP BY 1 ORDER BY 2 DESC
            """,
            (c.company_id,),
        )
        source_summary = [
            {
                "source": r[0], "count": r[1],
                "mean_sentiment": round(float(r[2]), 3) if r[2] is not None else None,
                "positive": r[3], "negative": r[4], "neutral": r[5],
            }
            for r in cur.fetchall()
        ]

        # Event study for this company + universe sentiment validation
        df = load_event_frame(conn, company_id=c.company_id)
        company_study: Dict[str, Any] = {"events": int(len(df)), "by_event_type": [], "by_sentiment": [], "recent": []}
        if not df.empty:
            company_study["by_event_type"] = summarise_frame(df, "event_type", min_n=3)
            company_study["by_sentiment"] = summarise_frame(df, "label", min_n=3)
            rec = df.sort_values("event_day", ascending=False).head(30)
            company_study["recent"] = [
                {
                    "event_day": r["event_day"], "source": r["source"], "title": r["title"],
                    "event_type": r["event_type"],
                    "sentiment": float(r["sentiment"]) if r["sentiment"] is not None and r["sentiment"] == r["sentiment"] else None,
                    "label": r["label"],
                    "car_0_pct": round(float(r["car_0"]) * 100, 2) if r["car_0"] == r["car_0"] else None,
                    "car_0_1_pct": round(float(r["car_0_1"]) * 100, 2) if r["car_0_1"] == r["car_0_1"] else None,
                    "car_0_5_pct": round(float(r["car_0_5"]) * 100, 2) if r["car_0_5"] == r["car_0_5"] else None,
                    "car_0_20_pct": round(float(r["car_0_20"]) * 100, 2) if r["car_0_20"] == r["car_0_20"] else None,
                }
                for _, r in rec.iterrows()
            ]
        universe_study = _cached_study(conn)

        return _clean({
            "company": {"symbol": c.symbol, "name": c.company_name, "sector": c.sector_name},
            "agent": agent,
            "live_multi_source": live_ms,
            "relative_behaviour": rel_beh,
            "price_context": price_context,
            "stored_items": items,
            "source_summary": source_summary,
            "event_study": company_study,
            "universe_validation": universe_study.get("sentiment_validation"),
        })
    finally:
        conn.close()
