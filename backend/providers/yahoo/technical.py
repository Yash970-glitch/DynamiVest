from __future__ import annotations

import pandas as pd

from backend.providers.yahoo.client import YahooClient


class TechnicalAPI:
    """
    High-level API for technical market data.

    Responsibilities:
        - Request historical market data from YahooClient.
        - Hide Yahoo-specific implementation details.
    """

    def __init__(self, client: YahooClient):
        self.client = client

    # --------------------------------------------------
    # Private Helper
    # --------------------------------------------------

    def _format_symbol(self, symbol: str) -> str:
        """
        Convert DynamiVest symbol into Yahoo Finance symbol.

        Example:
            ITC -> ITC.NS
            TCS -> TCS.NS
        """
        return f"{symbol}.NS"

    # --------------------------------------------------
    # Daily History
    # --------------------------------------------------

    def get_daily_history(self, symbol: str) -> pd.DataFrame:

        yahoo_symbol = self._format_symbol(symbol)

        return self.client.get_history(
            symbol=yahoo_symbol,
            period="6mo",
            interval="1d",
        )

    # --------------------------------------------------
    # 4 Hour History
    # --------------------------------------------------

    def get_4h_history(self, symbol: str) -> pd.DataFrame:

        yahoo_symbol = self._format_symbol(symbol)

        return self.client.get_history(
            symbol=yahoo_symbol,
            period="60d",
            interval="1h",
        )