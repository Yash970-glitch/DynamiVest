"""
FinEdge Price API

Provides historical adjusted daily OHLCV data.
"""

from backend.providers.finedge.client import FinEdgeClient


class PriceAPI:

    def __init__(self, client: FinEdgeClient):
        self.client = client

    def get_historical_adjusted_price(
        self,
        symbol: str,
        from_year: int = 2018,
        to_year: int | None = None,
    ):

        params = {
            "from": from_year,
        }

        if to_year is not None:
            params["to"] = to_year

        endpoint = f"/daily-quotes/{symbol}"

        return self.client.get(
            endpoint=endpoint,
            params=params,
        )