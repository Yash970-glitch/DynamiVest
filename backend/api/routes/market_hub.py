"""
Market Sentiment & Intelligence workspace endpoints: full stored regime,
RRG sector rotation, forward bias, cross-asset spillovers, historical analogues,
and the stored regime history timeline from Postgres.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query

from backend.api.routes.insights import _clean
from backend.database.connection import get_connection

router = APIRouter(prefix="/market-hub", tags=["Market Sentiment Hub"])


@router.get("/overview", summary="Full Market Sentiment analysis, historical regime timeline, and feature store context")
def market_overview(as_of_date: Optional[date] = Query(None, description="Inspect a stored snapshot for this date")):
    conn = get_connection()
    try:
        cur = conn.cursor()

        # 1. Selected or latest stored MARKET_INTELLIGENCE analysis
        if as_of_date is not None:
            cur.execute(
                """
                SELECT analysis_id, data_as_of, analysis_timestamp, confidence_score, structured_output
                FROM agent_analyses
                WHERE agent_type = 'MARKET_INTELLIGENCE' AND entity_type = 'MARKET'
                  AND status = 'COMPLETED' AND data_as_of <= %s
                ORDER BY data_as_of DESC, analysis_timestamp DESC
                LIMIT 1
                """,
                (as_of_date,),
            )
        else:
            cur.execute(
                """
                SELECT analysis_id, data_as_of, analysis_timestamp, confidence_score, structured_output
                FROM agent_analyses
                WHERE agent_type = 'MARKET_INTELLIGENCE' AND entity_type = 'MARKET' AND status = 'COMPLETED'
                ORDER BY data_as_of DESC, analysis_timestamp DESC
                LIMIT 1
                """
            )
        row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="No stored Market Sentiment analysis found.")

        current = {
            "analysis_id": row[0],
            "data_as_of": row[1],
            "analysis_timestamp": row[2],
            "confidence": float(row[3]) if row[3] is not None else None,
            "output": row[4],
        }

        # 2. Historical timeline of stored MARKET_INTELLIGENCE runs (one per data_as_of)
        cur.execute(
            """
            SELECT DISTINCT ON (data_as_of)
                   data_as_of, analysis_timestamp,
                   structured_output->'market_regime'->>'regime_name' AS regime_name,
                   (structured_output->'market_regime'->>'overall_market_health')::float AS health,
                   (structured_output->'market_regime'->>'trend_score')::float AS trend,
                   (structured_output->'market_regime'->>'breadth_score')::float AS breadth,
                   (structured_output->'market_regime'->>'volatility_score')::float AS vol,
                   (structured_output->'market_regime'->>'macro_stress_score')::float AS macro,
                   (structured_output->>'system_connectedness_pct')::float AS connectedness,
                   structured_output->'synthesis'->>'primary_regime_bias' AS bias
            FROM agent_analyses
            WHERE agent_type = 'MARKET_INTELLIGENCE' AND entity_type = 'MARKET' AND status = 'COMPLETED'
            ORDER BY data_as_of DESC, analysis_timestamp DESC
            LIMIT 120
            """
        )
        history = [
            {
                "data_as_of": r[0],
                "analysis_timestamp": r[1],
                "regime_name": r[2],
                "health": r[3],
                "trend": r[4],
                "breadth": r[5],
                "volatility": r[6],
                "macro_stress": r[7],
                "connectedness_pct": r[8],
                "bias": r[9],
            }
            for r in cur.fetchall()
        ]
        history.reverse()

        # 3. Stored feature store context (market_breadth_features + NIF50 index features)
        cur.execute(
            """
            SELECT (feature_datetime AT TIME ZONE 'Asia/Kolkata')::date,
                   indexes_positive_1d_pct, indexes_positive_5d_pct, indexes_positive_21d_pct,
                   indexes_positive_63d_pct, indexes_above_ema50_pct, indexes_above_ema200_pct,
                   valid_indexes_count, total_indexes_count
            FROM market_breadth_features
            WHERE timeframe = '1d'
            ORDER BY feature_datetime DESC
            LIMIT 1
            """
        )
        b_row = cur.fetchone()
        breadth_features = None
        if b_row:
            breadth_features = {
                "as_of": b_row[0],
                "positive_1d_pct": float(b_row[1]) if b_row[1] is not None else None,
                "positive_5d_pct": float(b_row[2]) if b_row[2] is not None else None,
                "positive_21d_pct": float(b_row[3]) if b_row[3] is not None else None,
                "positive_63d_pct": float(b_row[4]) if b_row[4] is not None else None,
                "above_ema50_pct": float(b_row[5]) if b_row[5] is not None else None,
                "above_ema200_pct": float(b_row[6]) if b_row[6] is not None else None,
                "valid_indexes": b_row[7],
                "total_indexes": b_row[8],
            }

        cur.execute(
            """
            SELECT (f.feature_datetime AT TIME ZONE 'Asia/Kolkata')::date,
                   f.market_return_1d, f.market_return_5d, f.market_return_21d, f.market_return_63d, f.market_return_126d,
                   f.price_vs_ema20, f.price_vs_ema50, f.price_vs_ema200,
                   f.market_volatility_20d, f.market_volatility_60d, f.market_drawdown_252d
            FROM market_index_features f
            JOIN market_indexes i ON i.index_id = f.index_id
            WHERE i.index_symbol = 'NIF50' AND f.timeframe = '1d'
            ORDER BY f.feature_datetime DESC
            LIMIT 1
            """
        )
        m_row = cur.fetchone()
        nifty_features = None
        if m_row:
            nifty_features = {
                "as_of": m_row[0],
                "return_1d_pct": round(float(m_row[1]) * 100, 2) if m_row[1] is not None else None,
                "return_5d_pct": round(float(m_row[2]) * 100, 2) if m_row[2] is not None else None,
                "return_21d_pct": round(float(m_row[3]) * 100, 2) if m_row[3] is not None else None,
                "return_63d_pct": round(float(m_row[4]) * 100, 2) if m_row[4] is not None else None,
                "return_126d_pct": round(float(m_row[5]) * 100, 2) if m_row[5] is not None else None,
                "price_vs_ema20_pct": round(float(m_row[6]) * 100, 2) if m_row[6] is not None else None,
                "price_vs_ema50_pct": round(float(m_row[7]) * 100, 2) if m_row[7] is not None else None,
                "price_vs_ema200_pct": round(float(m_row[8]) * 100, 2) if m_row[8] is not None else None,
                "vol_20d_pct": round(float(m_row[9]) * 100, 2) if m_row[9] is not None else None,
                "vol_60d_pct": round(float(m_row[10]) * 100, 2) if m_row[10] is not None else None,
                "drawdown_252d_pct": round(float(m_row[11]) * 100, 2) if m_row[11] is not None else None,
            }

        return _clean({
            "current": current,
            "history": history,
            "breadth_features": breadth_features,
            "nifty_features": nifty_features,
        })
    finally:
        conn.close()


@router.post("/refresh", summary="Re-run Market Sentiment agent on latest stored market data")
def refresh_market_sentiment(as_of_date: Optional[date] = Query(None)):
    from backend.agents.market_sentiment.agent import MarketSentimentAgent

    MarketSentimentAgent().run_analysis(as_of_date=as_of_date)
    return market_overview(as_of_date=as_of_date)
