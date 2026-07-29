"""
FinEdge Financial API
"""

from backend.providers.finedge.client import FinEdgeClient


class FinancialAPI:

    def __init__(self, client: FinEdgeClient):
        self.client = client

    def get_financial_statements(
        self,
        symbol: str,
        statement_type: str,
        statement_code: str,
        period: str,
    ):

        endpoint = f"/financials/{symbol}"

        params = {
            "statement_type": statement_type,
            "statement_code": statement_code,
            "period": period,
        }

        return self.client.get(
            endpoint=endpoint,
            params=params,
        )