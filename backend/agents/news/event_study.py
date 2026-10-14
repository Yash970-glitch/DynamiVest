"""
Event Study & Post-Catalyst Realized Return Engine

Evaluates short and medium-term post-event price reactions (+1D, +3D, +5D, +20D)
using DynamiVest's historical stock prices in `price_history`.
If price history has not yet elapsed (e.g. today's breaking news), explicitly returns
market_reaction: UNAVAILABLE without fabricating results.
"""

import logging
from datetime import datetime, date
from typing import Any, Dict, List, Optional
import pandas as pd

from backend.agents.news.schema import HistoricalReaction, NewsEvent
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
        calculate realized 1D, 3D, 5D, and 20D returns if enough trading days have elapsed.
        """
        if not event.company_id or not event.published_at:
            event.historical_reaction = HistoricalReaction(status="UNAVAILABLE")
            return event

        event_date = event.published_at.date() if isinstance(event.published_at, datetime) else event.published_at

        try:
            conn = get_connection()
            with conn.cursor() as cur:
                # Retrieve daily price records from event date onwards
                cur.execute(
                    """
                    SELECT candle_datetime, close_price
                    FROM price_history_clean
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
                        FROM price_history_clean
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
                            FROM price_history_clean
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
                        ret_1d = (float(rows[1][1]) - base_price) / base_price
                        ret_3d = (float(rows[3][1]) - base_price) / base_price if len(rows) >= 4 else None
                        ret_5d = (float(rows[5][1]) - base_price) / base_price if len(rows) >= 6 else None
                        ret_20d = (float(rows[20][1]) - base_price) / base_price if len(rows) >= 21 else None

                        event.historical_reaction = HistoricalReaction(
                            status="AVAILABLE",
                            return_1d=ret_1d,
                            return_3d=ret_3d,
                            return_5d=ret_5d,
                            return_20d=ret_20d,
                        )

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
                                    round(ret_1d, 4) if ret_1d is not None else None,
                                    round(ret_5d, 4) if ret_5d is not None else None,
                                    round(ret_20d, 4) if ret_20d is not None else None,
                                    event.event_id,
                                ),
                            )
                            conn.commit()
                else:
                    event.historical_reaction = HistoricalReaction(status="UNAVAILABLE")

            conn.close()
        except Exception as e:
            logger.error(f"Failed to evaluate returns for event {event.event_id}: {e}")
            event.historical_reaction = HistoricalReaction(status="UNAVAILABLE")

        return event
