import yfinance as yf


class YahooClient:

    def get_chart(self, symbol: str, range_period: str = "5y", interval: str = "1d"):
        """Fetch chart DataFrame for a given Yahoo Finance ticker using yfinance."""
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=range_period, interval=interval)
        return df

    def get_history(self, symbol: str, range_period: str = "5y", interval: str = "1d"):
        """Fetch historical price data for a symbol using yfinance."""
        return self.get_chart(symbol=symbol, range_period=range_period, interval=interval)
