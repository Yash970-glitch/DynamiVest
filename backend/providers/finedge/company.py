from backend.providers.finedge.client import FinEdgeClient


class CompanyAPI:

    def __init__(self, client: FinEdgeClient):
        self.client = client

    def get_company_profile(self, symbol: str):

        endpoint = f"/company-profile/{symbol}"

        return self.client.get(endpoint=endpoint)