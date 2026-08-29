"""
Yahoo Technical API

Provides historical stock prices using Yahoo Finance.
Automatically appends '.NS' for Indian equity stock symbols (e.g. TCS -> TCS.NS).
"""

from backend.providers.yahoo.client import YahooClient


class TechnicalAPI:

    def __init__(self, client: YahooClient | None = None):
        self.client = client or YahooClient()

    def get_history(self, symbol: str, range_period: str = "5y", interval: str = "1d"):
        """
        Fetch historical price data for a stock symbol.
        Automatically formats Indian equity symbols (e.g., 'TCS' -> 'TCS.NS').
        """
        clean_symbol = symbol.strip().upper()
        if not clean_symbol.endswith(".NS") and not clean_symbol.endswith(".BO") and not clean_symbol.startswith("^"):
            yahoo_symbol = f"{clean_symbol}.NS"
        else:
            yahoo_symbol = clean_symbol

        return self.client.get_history(
            symbol=yahoo_symbol,
            range_period=range_period,
            interval=interval,
        )
