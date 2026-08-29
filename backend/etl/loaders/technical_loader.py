"""
Technical Loader

Handles database operations related to technical market data.
"""

from backend.etl.loaders.base_loader import BaseLoader


class TechnicalLoader(BaseLoader):

    def save_price_history(
        self,
        symbol: str,
        timeframe: str,
        records: list[dict],
    ):
        """
        Save normalized price history into price_history.
        """

        company_id = self.get_company_id(symbol)
        provider_id = self.get_provider_id("FinEdge")

        for record in records:

            self.insert(
                """
                INSERT INTO price_history
                (
                    company_id,
                    provider_id,
                    timeframe,
                    candle_datetime,
                    open_price,
                    high_price,
                    low_price,
                    close_price,
                    adjusted_close,
                    volume
                )
                VALUES
                (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s
                )
                ON CONFLICT
                (
                    company_id,
                    timeframe,
                    candle_datetime
                )
                DO UPDATE SET
                    provider_id = EXCLUDED.provider_id,
                    open_price = EXCLUDED.open_price,
                    high_price = EXCLUDED.high_price,
                    low_price = EXCLUDED.low_price,
                    close_price = EXCLUDED.close_price,
                    adjusted_close = EXCLUDED.adjusted_close,
                    volume = EXCLUDED.volume,
                    updated_at = CURRENT_TIMESTAMP;
                """,
                (
                    company_id,
                    provider_id,
                    timeframe,
                    record["candle_datetime"],
                    record["open_price"],
                    record["high_price"],
                    record["low_price"],
                    record["close_price"],
                    record["adjusted_close"],
                    record["volume"],
                ),
            )

        self.commit()