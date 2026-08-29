"""
Index Price Pipeline

Extracts 5-year historical OHLCV candles from Yahoo Finance, transforms them,
and loads them into index_price_history.
Owns transaction commit/rollback for atomic index price operations.
"""

from backend.etl.transform import Transformer
from backend.providers.yahoo.index import YahooIndexAPI


class IndexPricePipeline:

    def __init__(self, loader, yahoo_index_api: YahooIndexAPI | None = None):
        self.loader = loader
        self.yahoo_index_api = yahoo_index_api or YahooIndexAPI()

    def run(self, index_symbol: str, range_period: str = "5y"):
        """Extract, transform, and load 5-year historical index prices."""
        raw_data = self.yahoo_index_api.get_historical_index_prices(
            index_symbol=index_symbol,
            range_period=range_period,
        )

        transformer = Transformer()
        records = transformer.transform_yahoo_index_price(raw_data)

        if not records:
            raise ValueError(f"No valid price records extracted for index '{index_symbol}'.")

        try:
            self.loader.save_index_prices(
                index_symbol=index_symbol,
                records=records,
                provider_name="Yahoo Finance",
                timeframe="1d",
            )
            # Pipeline owns the transaction unit of work
            self.loader.commit()
            return records
        except Exception:
            self.loader.rollback()
            raise
