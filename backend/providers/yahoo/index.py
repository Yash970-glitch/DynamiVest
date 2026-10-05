"""
Yahoo Finance Index API

Provides historical market price data for market indexes via Yahoo Finance.
"""

from backend.providers.yahoo.client import YahooClient


class YahooIndexAPI:

    # Map DynamiVest/FinEdge index symbols to Yahoo Finance tickers
    TICKER_MAP = {
        "NIF50": "^NSEI",
        "SNSXSENSEX": "^BSESN",
        "NIFBAN": "^NSEBANK",
        "NIFIT": "^CNXIT",
        "NIF500": "^CRSLDX",
        "NIFFINSER": "NIFTY_FIN_SERVICE.NS",
        "NIFMID100": "NIFTY_MIDCAP_100.NS",
        "NIFFMC": "^CNXFMCG",
        "NIFAUT": "^CNXAUTO",
        "NIFPHA": "^CNXPHARMA",
        "NIFMET": "^CNXMETAL",
        "NIFENE": "^CNXENERGY",
        "NIFREA": "^CNXREALTY",
        "NIFINF": "^CNXINFRA",
        "NIFCONDUR": "NIFTY_CONSR_DURBL.NS",
        "NIFOILGAS": "NIFTY_OIL_AND_GAS.NS",
        "INDVIX": "^INDIAVIX",
        # Macro Commodities & FX
        "GOLD": "GC=F",
        "CRUDEOIL": "CL=F",
        "COPPER": "HG=F",
        "SILVER": "SI=F",
        "USDINR": "USDINR=X",
    }

    def __init__(self, client: YahooClient | None = None):
        self.client = client or YahooClient()

    def get_yahoo_ticker(self, index_symbol: str) -> str | None:
        """Get mapped Yahoo Finance ticker for an index symbol."""
        return self.TICKER_MAP.get(index_symbol.upper().strip())

    def get_historical_index_prices(
        self,
        index_symbol: str,
        range_period: str | None = "5y",
        start: str | None = None,
        end: str | None = None,
    ):
        """Fetch historical price candles for a market index from Yahoo Finance."""
        ticker = self.get_yahoo_ticker(index_symbol)

        if not ticker:
            raise ValueError(f"No Yahoo Finance ticker mapping configured for index '{index_symbol}'.")

        return self.client.get_chart(
            symbol=ticker,
            range_period=range_period,
            interval="1d",
            start=start,
            end=end,
        )
