"""
Index Price Loader

Handles database operations for loading index price history into index_price_history.
Loaders execute database statements without committing transactions.
Transaction ownership belongs to Pipelines or high-level callers.
"""

from backend.etl.loaders.base_loader import BaseLoader


class IndexPriceLoader(BaseLoader):

    def get_index_id(self, index_symbol: str, provider_name: str = "FinEdge") -> int:
        """Get index_id from market_indexes by index_symbol and provider_name."""
        provider_id = self.get_provider_id(provider_name)

        row = self.fetch_one(
            """
            SELECT index_id
            FROM market_indexes
            WHERE index_symbol = %s AND provider_id = %s;
            """,
            (index_symbol, provider_id),
        )

        if row is None:
            # Fallback to symbol lookup if index master record was created without provider_id filter
            row = self.fetch_one(
                """
                SELECT index_id
                FROM market_indexes
                WHERE index_symbol = %s;
                """,
                (index_symbol,),
            )

        if row is None:
            raise ValueError(f"Index '{index_symbol}' not found in market_indexes table.")

        return row[0]

    def save_index_prices(
        self,
        index_symbol: str,
        records: list[dict],
        provider_name: str = "Yahoo Finance",
        timeframe: str = "1d",
    ):
        """
        Save normalized index price candles into index_price_history.
        Note: Does NOT commit transaction. Call commit() on pipeline.
        """
        index_id = self.get_index_id(index_symbol=index_symbol, provider_name="FinEdge")
        provider_id = self.get_provider_id(provider_name)

        for record in records:
            self.insert(
                """
                INSERT INTO index_price_history
                (
                    index_id,
                    provider_id,
                    timeframe,
                    candle_datetime,
                    open_price,
                    high_price,
                    low_price,
                    close_price,
                    volume,
                    points_change,
                    change_pct
                )
                VALUES
                (
                    %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s
                )
                ON CONFLICT (index_id, timeframe, candle_datetime)
                DO UPDATE SET
                    provider_id = EXCLUDED.provider_id,
                    open_price = EXCLUDED.open_price,
                    high_price = EXCLUDED.high_price,
                    low_price = EXCLUDED.low_price,
                    close_price = EXCLUDED.close_price,
                    volume = EXCLUDED.volume,
                    points_change = EXCLUDED.points_change,
                    change_pct = EXCLUDED.change_pct,
                    updated_at = CURRENT_TIMESTAMP;
                """,
                (
                    index_id,
                    provider_id,
                    timeframe,
                    record["candle_datetime"],
                    record["open_price"],
                    record["high_price"],
                    record["low_price"],
                    record["close_price"],
                    record.get("volume"),
                    record.get("points_change"),
                    record.get("change_pct"),
                ),
            )
