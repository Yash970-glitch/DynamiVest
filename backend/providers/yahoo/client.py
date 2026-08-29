import yfinance as yf


class YahooClient:

    def get_chart(self, symbol: str, range_period: str = "5y", interval: str = "1d"):
        """Fetch chart DataFrame for a given Yahoo Finance ticker using yfinance."""
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=range_period, interval=interval)
        return df
