"""
Technical Feature Loader

Handles batch insertion, upserting, and duplicate prevention of precomputed technical
features into the technical_features PostgreSQL table.
"""

from datetime import datetime
from typing import List, Optional, Tuple
import pandas as pd
from psycopg2.extras import execute_batch
from backend.etl.loaders.base_loader import BaseLoader


class TechnicalFeatureLoader(BaseLoader):
    """
    Database loader for precomputed technical features.
    Provides flexible duplicate handling:
      - 'upsert': Updates existing records if recalculation occurs.
      - 'skip': Ignores existing records (DO NOTHING) for fast incremental loading.
    Note: Does NOT commit internally; transaction ownership belongs to calling pipeline/script.
    """

    def fetch_price_history(
        self,
        company_id: int,
        timeframe: str = "1d",
        since_datetime: Optional[datetime] = None,
    ) -> pd.DataFrame:
        """
        Fetch OHLCV price history for a given company ordered chronologically.
        If since_datetime is provided, fetches candles on or after that timestamp.
        """
        if since_datetime:
            query = """
                SELECT
                    candle_datetime,
                    open_price,
                    high_price,
                    low_price,
                    close_price,
                    volume
                FROM price_history_clean
                WHERE company_id = %s AND timeframe = %s AND candle_datetime >= %s
                ORDER BY candle_datetime ASC;
            """
            self.cursor.execute(query, (company_id, timeframe, since_datetime))
        else:
            query = """
                SELECT
                    candle_datetime,
                    open_price,
                    high_price,
                    low_price,
                    close_price,
                    volume
                FROM price_history_clean
                WHERE company_id = %s AND timeframe = %s
                ORDER BY candle_datetime ASC;
            """
            self.cursor.execute(query, (company_id, timeframe))

        rows = self.cursor.fetchall()

        if not rows:
            return pd.DataFrame()

        df = pd.DataFrame(rows, columns=[
            "candle_datetime",
            "open_price",
            "high_price",
            "low_price",
            "close_price",
            "volume"
        ])
        return df

    def get_latest_feature_datetime(self, company_id: int, timeframe: str = "1d") -> Optional[datetime]:
        """
        Returns the most recent feature_datetime already stored in technical_features for this company.
        Returns None if no features exist.
        """
        query = """
            SELECT MAX(feature_datetime)
            FROM technical_features
            WHERE company_id = %s AND timeframe = %s;
        """
        self.cursor.execute(query, (company_id, timeframe))
        row = self.cursor.fetchone()
        return row[0] if row and row[0] is not None else None

    def get_feature_count(self, company_id: int, timeframe: str = "1d") -> int:
        """
        Returns the total number of precomputed feature rows stored for this company.
        """
        query = """
            SELECT COUNT(*)
            FROM technical_features
            WHERE company_id = %s AND timeframe = %s;
        """
        self.cursor.execute(query, (company_id, timeframe))
        row = self.cursor.fetchone()
        return row[0] if row else 0

    def save_features(
        self,
        company_id: int,
        features_df: pd.DataFrame,
        timeframe: str = "1d",
        mode: str = "upsert",
    ) -> int:
        """
        Save calculated features DataFrame into technical_features table using batch execution.

        Parameters:
            company_id: ID of the company.
            features_df: DataFrame with computed feature columns.
            timeframe: Candle timeframe (default '1d').
            mode: 'upsert' (update existing rows) or 'skip' (DO NOTHING on duplicate conflict).
        """
        if features_df.empty:
            return 0

        if mode == "skip":
            conflict_clause = "ON CONFLICT (company_id, timeframe, feature_datetime) DO NOTHING;"
        else:  # 'upsert'
            conflict_clause = """
                ON CONFLICT (company_id, timeframe, feature_datetime)
                DO UPDATE SET
                    price_vs_ema20 = EXCLUDED.price_vs_ema20,
                    price_vs_ema50 = EXCLUDED.price_vs_ema50,
                    price_vs_ema200 = EXCLUDED.price_vs_ema200,
                    ema20_vs_ema50 = EXCLUDED.ema20_vs_ema50,
                    ema50_vs_ema200 = EXCLUDED.ema50_vs_ema200,
                    return_5d = EXCLUDED.return_5d,
                    return_20d = EXCLUDED.return_20d,
                    return_60d = EXCLUDED.return_60d,
                    rsi_14 = EXCLUDED.rsi_14,
                    macd_histogram = EXCLUDED.macd_histogram,
                    atr_pct = EXCLUDED.atr_pct,
                    volatility_20d = EXCLUDED.volatility_20d,
                    drawdown_252d = EXCLUDED.drawdown_252d,
                    volume_ratio_20d = EXCLUDED.volume_ratio_20d,
                    calculation_version = EXCLUDED.calculation_version,
                    updated_at = CURRENT_TIMESTAMP;
            """

        insert_sql = f"""
            INSERT INTO technical_features (
                company_id, timeframe, feature_datetime,
                price_vs_ema20, price_vs_ema50, price_vs_ema200, ema20_vs_ema50, ema50_vs_ema200,
                return_5d, return_20d, return_60d, rsi_14, macd_histogram,
                atr_pct, volatility_20d, drawdown_252d, volume_ratio_20d,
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
                company_id,
                timeframe,
                row["feature_datetime"],
                val("price_vs_ema20"),
                val("price_vs_ema50"),
                val("price_vs_ema200"),
                val("ema20_vs_ema50"),
                val("ema50_vs_ema200"),
                val("return_5d"),
                val("return_20d"),
                val("return_60d"),
                val("rsi_14"),
                val("macd_histogram"),
                val("atr_pct"),
                val("volatility_20d"),
                val("drawdown_252d"),
                val("volume_ratio_20d"),
                str(row.get("calculation_version", "v1")),
            ))

        execute_batch(self.cursor, insert_sql, records, page_size=1000)
        return len(records)
