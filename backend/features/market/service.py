"""
Market Feature Service

Provides query access to precomputed index-level market features
and cross-index market breadth features for agents and analytical pipelines.
"""

from datetime import datetime
from typing import Dict, List, Optional
import pandas as pd
from backend.database.connection import get_connection


class MarketFeatureService:
    """Service to fetch and inspect precomputed market features."""

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self.conn = connection or get_connection()

    def get_index_features(
        self,
        index_symbol: str,
        timeframe: str = "1d",
        as_of_date: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> pd.DataFrame:
        """
        Fetch computed market features for an index by its symbol (e.g. 'NIF50', 'NIFBAN', 'NIFIT').
        If as_of_date is provided (YYYY-MM-DD), fetches features on or before that date.
        Returns DataFrame ordered chronologically ascending.
        """
        cursor = self.conn.cursor()
        try:
            params = [index_symbol, timeframe]
            date_clause = ""
            if as_of_date:
                date_clause = " AND mif.feature_datetime <= %s"
                params.append(as_of_date)

            query = f"""
                SELECT
                    mi.index_symbol,
                    mi.index_name,
                    mif.timeframe,
                    mif.feature_datetime,
                    mif.market_return_1d,
                    mif.market_return_5d,
                    mif.market_return_21d,
                    mif.market_return_63d,
                    mif.market_return_126d,
                    mif.price_vs_ema20,
                    mif.price_vs_ema50,
                    mif.price_vs_ema200,
                    mif.ema20_vs_ema50,
                    mif.ema50_vs_ema200,
                    mif.market_volatility_20d,
                    mif.market_volatility_60d,
                    mif.market_atr_pct,
                    mif.market_drawdown_252d,
                    mif.calculation_version
                FROM market_index_features mif
                JOIN market_indexes mi ON mif.index_id = mi.index_id
                WHERE mi.index_symbol = %s AND mif.timeframe = %s{date_clause}
                ORDER BY mif.feature_datetime DESC
            """
            if limit:
                query += f" LIMIT {int(limit)}"

            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()
            if not rows:
                return pd.DataFrame()

            cols = [desc[0] for desc in cursor.description]
            df = pd.DataFrame(rows, columns=cols)
            return df.sort_values("feature_datetime").reset_index(drop=True)
        finally:
            cursor.close()

    def get_market_breadth(
        self,
        timeframe: str = "1d",
        as_of_date: Optional[str] = None,
        min_participating_indexes: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> pd.DataFrame:
        """
        Fetch market breadth features.
        If as_of_date is provided, fetches features on or before that date.
        If min_participating_indexes is provided, filters for dates with at least that many active indexes.
        Returns DataFrame ordered chronologically ascending.
        """
        cursor = self.conn.cursor()
        try:
            params = [timeframe]
            where_clauses = ["timeframe = %s"]

            if as_of_date:
                where_clauses.append("feature_datetime <= %s")
                params.append(as_of_date)

            if min_participating_indexes:
                where_clauses.append("valid_indexes_count >= %s")
                params.append(min_participating_indexes)

            where_sql = " AND ".join(where_clauses)

            query = f"""
                SELECT
                    timeframe,
                    feature_datetime,
                    indexes_positive_1d_pct,
                    indexes_positive_5d_pct,
                    indexes_positive_21d_pct,
                    indexes_positive_63d_pct,
                    indexes_positive_126d_pct,
                    indexes_above_ema50_pct,
                    indexes_above_ema200_pct,
                    valid_indexes_count,
                    total_indexes_count,
                    calculation_version
                FROM market_breadth_features
                WHERE {where_sql}
                ORDER BY feature_datetime DESC
            """
            if limit:
                query += f" LIMIT {int(limit)}"

            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()
            if not rows:
                return pd.DataFrame()

            cols = [desc[0] for desc in cursor.description]
            df = pd.DataFrame(rows, columns=cols)
            return df.sort_values("feature_datetime").reset_index(drop=True)
        finally:
            cursor.close()

    def get_latest_full_participation_date(self, min_indexes: int = 14) -> Optional[datetime]:
        """
        Return the latest trading date where full sectoral market participation exists (>= min_indexes).
        """
        cursor = self.conn.cursor()
        try:
            query = """
                SELECT MAX(feature_datetime)
                FROM market_breadth_features
                WHERE valid_indexes_count >= %s AND indexes_positive_1d_pct IS NOT NULL;
            """
            cursor.execute(query, (min_indexes,))
            row = cursor.fetchone()
            return row[0] if row and row[0] is not None else None
        finally:
            cursor.close()

    def get_market_regime_snapshot(
        self,
        timeframe: str = "1d",
        as_of_date: Optional[str] = None,
        require_full_participation: bool = False,
    ) -> Dict[str, any]:
        """
        Return a high-level summary of the market regime across NIFTY 50,
        INDIA VIX, and overall market breadth as of a specific date or latest full-participation date.
        """
        target_date = as_of_date
        if require_full_participation and not target_date:
            full_date = self.get_latest_full_participation_date(min_indexes=14)
            if full_date:
                target_date = str(full_date)[:10]

        nifty_df = self.get_index_features("NIF50", timeframe=timeframe, as_of_date=target_date, limit=1)
        vix_df = self.get_index_features("INDVIX", timeframe=timeframe, as_of_date=target_date, limit=1)
        breadth_df = self.get_market_breadth(timeframe=timeframe, as_of_date=target_date, limit=1)

        snapshot = {
            "timeframe": timeframe,
            "latest_date": target_date,
            "nifty_50": None,
            "india_vix": None,
            "market_breadth": None,
        }

        if not nifty_df.empty:
            snapshot["nifty_50"] = nifty_df.iloc[-1].to_dict()
            snapshot["latest_date"] = str(nifty_df.iloc[-1]["feature_datetime"])[:10]

        if not vix_df.empty:
            snapshot["india_vix"] = vix_df.iloc[-1].to_dict()

        if not breadth_df.empty:
            snapshot["market_breadth"] = breadth_df.iloc[-1].to_dict()

        return snapshot

    def close(self):
        if not self._external_conn and self.conn:
            self.conn.close()
