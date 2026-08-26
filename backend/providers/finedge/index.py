"""
FinEdge Index API
"""

from backend.providers.finedge.client import FinEdgeClient


class IndexAPI:

    def __init__(self, client: FinEdgeClient):
        self.client = client

    def get_index_master(self):

        endpoint = "/index/master"

        return self.client.get(endpoint=endpoint)