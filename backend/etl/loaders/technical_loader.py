"""
Technical Loader

Purpose:
    Handles all database operations related to technical market data.
"""

from backend.etl.loaders.base_loader import BaseLoader


class TechnicalLoader(BaseLoader):

    def save_price_history(
        self,
        symbol: str,
        timeframe: str,
        dataframe,
    ):
        """
        Save historical price data into price_history table.
        """

        company_id = self.get_company_id(symbol)
        provider_id = self.get_provider_id("Yahoo Finance")

        for timestamp, row in dataframe.iterrows():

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
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT
                (
                    company_id,
                    timeframe,
                    candle_datetime
                )
                DO NOTHING;
                """,
                (
                    company_id,
                    provider_id,
                    timeframe,
                    timestamp,
                    float(row["Open"]),
                    float(row["High"]),
                    float(row["Low"]),
                    float(row["Close"]),
                    float(row["Adj Close"]),
                    int(row["Volume"]),
                ),
            )

        self.commit()