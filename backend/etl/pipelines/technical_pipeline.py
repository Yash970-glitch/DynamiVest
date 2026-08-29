"""
Technical Pipeline

Loads historical daily market data from FinEdge.
"""

from backend.etl.transform import Transformer


class TechnicalPipeline:

    def __init__(self, technical_api, loader):

        self.technical_api = technical_api
        self.loader = loader

    def load_daily_history(
        self,
        symbol: str,
        from_year: int = 2018,
        to_year: int | None = None,
    ):

        raw_data = self.technical_api.get_historical_adjusted_price(
            symbol=symbol,
            from_year=from_year,
            to_year=to_year,
        )

        transformer = Transformer()

        records = transformer.transform_price_history(
            raw_data
        )

        if not records:
            raise ValueError(
                f"No valid price records available for {symbol}"
            )

        self.loader.save_price_history(
            symbol=symbol,
            timeframe="1d",
            records=records,
        )

        return records