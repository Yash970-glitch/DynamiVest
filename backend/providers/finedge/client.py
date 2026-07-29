"""
FinEdge HTTP Client
Responsible only for communicating with the FinEdge API.
"""

import requests

from backend.config.settings import (
    FINEDGE_BASE_URL,
    REQUEST_TIMEOUT,
)


class FinEdgeClient:

    def __init__(self, api_key: str):

        self.base_url = FINEDGE_BASE_URL
        self.api_key = api_key

        self.session = requests.Session()

        self.session.headers.update({
            "Accept": "application/json"
        })

    def get(self, endpoint: str, params: dict | None = None):

        if params is None:
            params = {}

        # Add API token automatically
        params["token"] = self.api_key

        response = self.session.get(
            url=f"{self.base_url}{endpoint}",
            params=params,
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

        return response.json()