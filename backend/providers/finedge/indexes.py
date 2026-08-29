"""
FinEdge Index API

Provides historical market-price data for market indexes.
"""

from backend.providers.finedge.client import FinEdgeClient


class IndexAPI:

    def __init__(self, client: FinEdgeClient):
        self.client = client

    def get_historical_price(
        self,
        index_symbol: str,
        from_date: str,
        to_date: str,
    ):

        params = {
            "index_symbol": index_symbol,
            "from_date": from_date,
            "to_date": to_date,
        }

        return self.client.get(
            endpoint="/index/market-price/history",
            params=params,
        )