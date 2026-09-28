"""
Market Feature Loader

Handles batch fetching of index price history and atomic upserting of
index-level and cross-index market breadth features into PostgreSQL tables.
"""

from datetime import datetime
from typing import Dict, List, Optional, Tuple
import numpy as np
import pandas as pd
from psycopg2.extras import execute_batch
from backend.etl.loaders.base_loader import BaseLoader


class MarketFeatureLoader(BaseLoader):
    """
    Database loader for precomputed market features (index-level and market breadth).
    Provides idempotent upsert / skip duplicate handling.
    Note: Does NOT commit internally; transaction ownership belongs to calling pipeline/script.
    """

    def fetch_market_indexes(self) -> pd.DataFrame:
        """Fetch all registered market indexes."""
        query = """
            SELECT
                index_id,
                provider_id,
                index_symbol,
                index_name,
                index_type,
                index_sub_type,
                exchange
            FROM market_indexes
            ORDER BY index_id ASC;
        """
        self.cursor.execute(query)
        rows = self.cursor.fetchall()
        if not rows:
            return pd.DataFrame()

        return pd.DataFrame(rows, columns=[
            "index_id", "provider_id", "index_symbol", "index_name",
            "index_type", "index_sub_type", "exchange"
        ])

    def fetch_index_price_history(
        self,
        index_id: int,
        timeframe: str = "1d",
        since_datetime: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Fetch OHLCV price history for a given market index ordered chronologically.
        """
        if since_datetime:
            query = """
                SELECT
                    candle_datetime,
                    open_price,
                    high_price,
                    low_price,
                    close_price,
                    volume,
                    turnover
                FROM index_price_history
                WHERE index_id = %s AND timeframe = %s AND candle_datetime >= %s
                ORDER BY candle_datetime ASC;
            """
            self.cursor.execute(query, (index_id, timeframe, since_datetime))
        else:
            query = """
                SELECT
                    candle_datetime,
                    open_price,
                    high_price,
                    low_price,
                    close_price,
                    volume,
                    turnover
                FROM index_price_history
                WHERE index_id = %s AND timeframe = %s
                ORDER BY candle_datetime ASC;
            """
            self.cursor.execute(query, (index_id, timeframe))

        rows = self.cursor.fetchall()
        if not rows:
            return pd.DataFrame()

        return pd.DataFrame(rows, columns=[
            "candle_datetime", "open_price", "high_price",
            "low_price", "close_price", "volume", "turnover"
        ])

    def save_index_features(
        self,
        index_id: int,
        features_df: pd.DataFrame,
        timeframe: str = "1d",
        mode: str = "upsert",
    ) -> int:
        """
        Save calculated index features into market_index_features table.
        """
        if features_df.empty:
            return 0

        if mode == "skip":
            conflict_clause = "ON CONFLICT (index_id, timeframe, feature_datetime) DO NOTHING;"
        else:
            conflict_clause = """
                ON CONFLICT (index_id, timeframe, feature_datetime)
                DO UPDATE SET
                    market_return_1d = EXCLUDED.market_return_1d,
                    market_return_5d = EXCLUDED.market_return_5d,
                    market_return_21d = EXCLUDED.market_return_21d,
                    market_return_63d = EXCLUDED.market_return_63d,
                    market_return_126d = EXCLUDED.market_return_126d,
                    price_vs_ema20 = EXCLUDED.price_vs_ema20,
                    price_vs_ema50 = EXCLUDED.price_vs_ema50,
                    price_vs_ema200 = EXCLUDED.price_vs_ema200,
                    ema20_vs_ema50 = EXCLUDED.ema20_vs_ema50,
                    ema50_vs_ema200 = EXCLUDED.ema50_vs_ema200,
                    market_volatility_20d = EXCLUDED.market_volatility_20d,
                    market_volatility_60d = EXCLUDED.market_volatility_60d,
                    market_atr_pct = EXCLUDED.market_atr_pct,
                    market_drawdown_252d = EXCLUDED.market_drawdown_252d,
                    calculation_version = EXCLUDED.calculation_version,
                    updated_at = CURRENT_TIMESTAMP;
            """

        insert_sql = f"""
            INSERT INTO market_index_features (
                index_id, timeframe, feature_datetime,
                market_return_1d, market_return_5d, market_return_21d, market_return_63d, market_return_126d,
                price_vs_ema20, price_vs_ema50, price_vs_ema200, ema20_vs_ema50, ema50_vs_ema200,
                market_volatility_20d, market_volatility_60d, market_atr_pct, market_drawdown_252d,
                calculation_version
            ) VALUES (
                %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s
            )
            {conflict_clause}
        """

        records: List[Tuple] = []
        for _, row in features_df.iterrows():
            def val(col: str):
                v = row.get(col)
                if pd.isna(v) or v is None:
                    return None
                return float(v)

            records.append((
                index_id,
                timeframe,
                row["feature_datetime"],
                val("market_return_1d"),
                val("market_return_5d"),
                val("market_return_21d"),
                val("market_return_63d"),
                val("market_return_126d"),
                val("price_vs_ema20"),
                val("price_vs_ema50"),
                val("price_vs_ema200"),
                val("ema20_vs_ema50"),
                val("ema50_vs_ema200"),
                val("market_volatility_20d"),
                val("market_volatility_60d"),
                val("market_atr_pct"),
                val("market_drawdown_252d"),
                str(row.get("calculation_version", "v1")),
            ))

        execute_batch(self.cursor, insert_sql, records, page_size=1000)
        return len(records)

    def save_breadth_features(
        self,
        breadth_df: pd.DataFrame,
        timeframe: str = "1d",
        mode: str = "upsert",
    ) -> int:
        """
        Save calculated market breadth features into market_breadth_features table.
        """
        if breadth_df.empty:
            return 0

        if mode == "skip":
            conflict_clause = "ON CONFLICT (timeframe, feature_datetime) DO NOTHING;"
        else:
            conflict_clause = """
                ON CONFLICT (timeframe, feature_datetime)
                DO UPDATE SET
                    indexes_positive_1d_pct = EXCLUDED.indexes_positive_1d_pct,
                    indexes_positive_5d_pct = EXCLUDED.indexes_positive_5d_pct,
                    indexes_positive_21d_pct = EXCLUDED.indexes_positive_21d_pct,
                    indexes_positive_63d_pct = EXCLUDED.indexes_positive_63d_pct,
                    indexes_positive_126d_pct = EXCLUDED.indexes_positive_126d_pct,
                    indexes_above_ema50_pct = EXCLUDED.indexes_above_ema50_pct,
                    indexes_above_ema200_pct = EXCLUDED.indexes_above_ema200_pct,
                    valid_indexes_count = EXCLUDED.valid_indexes_count,
                    total_indexes_count = EXCLUDED.total_indexes_count,
                    calculation_version = EXCLUDED.calculation_version,
                    updated_at = CURRENT_TIMESTAMP;
            """

        insert_sql = f"""
            INSERT INTO market_breadth_features (
                timeframe, feature_datetime,
                indexes_positive_1d_pct, indexes_positive_5d_pct, indexes_positive_21d_pct, indexes_positive_63d_pct, indexes_positive_126d_pct,
                indexes_above_ema50_pct, indexes_above_ema200_pct,
                valid_indexes_count, total_indexes_count,
                calculation_version
            ) VALUES (
                %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s,
                %s, %s,
                %s
            )
            {conflict_clause}
        """

        records: List[Tuple] = []
        for _, row in breadth_df.iterrows():
            def val(col: str):
                v = row.get(col)
                if pd.isna(v) or v is None:
                    return None
                return float(v)

            records.append((
                timeframe,
                row["feature_datetime"],
                val("indexes_positive_1d_pct"),
                val("indexes_positive_5d_pct"),
                val("indexes_positive_21d_pct"),
                val("indexes_positive_63d_pct"),
                val("indexes_positive_126d_pct"),
                val("indexes_above_ema50_pct"),
                val("indexes_above_ema200_pct"),
                int(row["valid_indexes_count"]) if pd.notna(row.get("valid_indexes_count")) else None,
                int(row["total_indexes_count"]) if pd.notna(row.get("total_indexes_count")) else None,
                str(row.get("calculation_version", "v1")),
            ))

        execute_batch(self.cursor, insert_sql, records, page_size=1000)
        return len(records)
