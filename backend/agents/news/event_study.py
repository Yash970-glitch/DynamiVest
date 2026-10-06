"""
Event Study & Post-Catalyst Realized Return Engine

Evaluates short and medium-term post-event price reaction (+1D, +5D, +20D)
using DynamiVest's historical stock prices in `price_history`.
"""

import logging
from datetime import datetime, date
from typing import Any, Dict, List, Optional
import pandas as pd

from backend.agents.news.schema import NewsEvent
from backend.database.connection import get_connection

logger = logging.getLogger(__name__)


class EventStudyEngine:
    """
    Computes realized post-catalyst returns using existing PostgreSQL price_history table.
    """

    def __init__(self):
        pass

    def evaluate_event_returns(self, event: NewsEvent) -> NewsEvent:
        """
        Check historical prices following the event's publication date and
        calculate realized 1D, 5D, and 20D returns if enough trading days have elapsed.
        """
        if not event.company_id or not event.published_at:
            return event

        event_date = event.published_at.date() if isinstance(event.published_at, datetime) else event.published_at

        try:
            conn = get_connection()
            with conn.cursor() as cur:
                # Retrieve daily price records from event date onwards
                cur.execute(
                    """
                    SELECT candle_datetime, close_price
                    FROM price_history
                    WHERE company_id = %s AND timeframe = '1D' AND candle_datetime >= %s
                    ORDER BY candle_datetime ASC
                    LIMIT 25;
                    """,
                    (event.company_id, event_date),
                )
                rows = cur.fetchall()

                if len(rows) < 2:
                    # Fallback: check if event was on a weekend, find price on closest prior day
                    cur.execute(
                        """
                        SELECT candle_datetime, close_price
                        FROM price_history
                        WHERE company_id = %s AND timeframe = '1D' AND candle_datetime <= %s
                        ORDER BY candle_datetime DESC
                        LIMIT 1;
                        """,
                        (event.company_id, event_date),
                    )
                    base_row = cur.fetchone()
                    if base_row:
                        cur.execute(
                            """
                            SELECT candle_datetime, close_price
                            FROM price_history
                            WHERE company_id = %s AND timeframe = '1D' AND candle_datetime > %s
                            ORDER BY candle_datetime ASC
                            LIMIT 25;
                            """,
                            (event.company_id, base_row[0]),
                        )
                        future_rows = cur.fetchall()
                        if future_rows:
                            rows = [base_row] + future_rows

                if len(rows) >= 2:
                    base_price = float(rows[0][1])
                    if base_price > 0:
                        # 1D Return (index 1)
                        ret_1d = (float(rows[1][1]) - base_price) / base_price
                        event.observed_return_1d = round(ret_1d, 4)

                        # 5D Return (index 5 if available, else latest available if >= 5 trading days)
                        if len(rows) >= 6:
                            ret_5d = (float(rows[5][1]) - base_price) / base_price
                            event.observed_return_5d = round(ret_5d, 4)

                        # 20D Return (index 20 if available)
                        if len(rows) >= 21:
                            ret_20d = (float(rows[20][1]) - base_price) / base_price
                            event.observed_return_20d = round(ret_20d, 4)

                        # Update database if event_id is present
                        if event.event_id:
                            cur.execute(
                                """
                                UPDATE news_events
                                SET observed_return_1d = %s,
                                    observed_return_5d = %s,
                                    observed_return_20d = %s
                                WHERE event_id = %s;
                                """,
                                (
                                    event.observed_return_1d,
                                    event.observed_return_5d,
                                    event.observed_return_20d,
                                    event.event_id,
                                ),
                            )
                            conn.commit()
            conn.close()
        except Exception as e:
            logger.error(f"Failed to evaluate returns for event {event.event_id}: {e}")

        return event

    def get_catalyst_study_statistics(self, catalyst_type: str) -> Dict[str, Any]:
        """
        Aggregate historical reaction statistics for a specific catalyst type.
        """
        try:
            conn = get_connection()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        COUNT(*) as event_count,
                        AVG(observed_return_1d) as avg_1d,
                        AVG(observed_return_5d) as avg_5d,
                        AVG(observed_return_20d) as avg_20d,
                        COUNT(CASE WHEN observed_return_5d > 0 THEN 1 END)::FLOAT / NULLIF(COUNT(observed_return_5d), 0) as win_rate_5d
                    FROM news_events
                    WHERE catalyst_type = %s AND observed_return_1d IS NOT NULL;
                    """,
                    (catalyst_type,),
                )
                row = cur.fetchone()
                if row and row[0] > 0:
                    return {
                        "catalyst_type": catalyst_type,
                        "sample_size": row[0],
                        "avg_return_1d": round(float(row[1] or 0.0), 4),
                        "avg_return_5d": round(float(row[2] or 0.0), 4),
                        "avg_return_20d": round(float(row[3] or 0.0), 4),
                        "win_rate_5d": round(float(row[4] or 0.0), 4),
                    }
            conn.close()
        except Exception as e:
            logger.error(f"Failed to get catalyst stats for {catalyst_type}: {e}")

        return {
            "catalyst_type": catalyst_type,
            "sample_size": 0,
            "avg_return_1d": 0.0,
            "avg_return_5d": 0.0,
            "avg_return_20d": 0.0,
            "win_rate_5d": 0.0,
        }
