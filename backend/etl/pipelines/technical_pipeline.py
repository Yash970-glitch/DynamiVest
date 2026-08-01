"""
Technical Pipeline

Purpose:
    Orchestrates the complete Technical ETL process.
"""

from backend.providers.yahoo.technical import TechnicalAPI
from backend.etl.loaders.technical_loader import TechnicalLoader


class TechnicalPipeline:

    def __init__(
        self,
        technical_api: TechnicalAPI,
        loader: TechnicalLoader,
    ):
        self.technical_api = technical_api
        self.loader = loader

    # -----------------------------------------
    # Daily Data
    # -----------------------------------------

    def load_daily_history(self, symbol: str):

        dataframe = self.technical_api.get_daily_history(symbol)

        # Flatten Yahoo MultiIndex columns
        dataframe.columns = dataframe.columns.get_level_values(0)

        self.loader.save_price_history(
            symbol=symbol,
            timeframe="1d",
            dataframe=dataframe,
        )

    # -----------------------------------------
    # 4 Hour Data
    # -----------------------------------------

    def load_4h_history(self, symbol: str):

        dataframe = self.technical_api.get_4h_history(symbol)

        # Flatten Yahoo MultiIndex columns
        dataframe.columns = dataframe.columns.get_level_values(0)

        self.loader.save_price_history(
            symbol=symbol,
            timeframe="4h",
            dataframe=dataframe,
        )