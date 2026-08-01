from __future__ import annotations

import yfinance as yf
import pandas as pd


class YahooClient:
    """
    Low-level Yahoo Finance client.

    Responsibility:
        - Connect to Yahoo Finance.
        - Fetch historical market data.
        - Return the raw DataFrame.

    This class does NOT:
        - Transform data
        - Resample data
        - Calculate indicators
        - Load into the database
    """

    def get_history(
        self,
        symbol: str,
        period: str,
        interval: str,
        auto_adjust: bool = False,
    ) -> pd.DataFrame:
        """
        Fetch historical market data from Yahoo Finance.

        Parameters
        ----------
        symbol : str
            Example: ITC.NS
        period : str
            Example: 6mo, 1y, 60d
        interval : str
            Example: 1d, 1h

        Returns
        -------
        pandas.DataFrame
        """

        data = yf.download(
            tickers=symbol,
            period=period,
            interval=interval,
            auto_adjust=auto_adjust,
            progress=False,
        )

        if data.empty:
            raise ValueError(f"No data returned for symbol: {symbol}")

        return data