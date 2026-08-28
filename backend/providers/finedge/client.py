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

    def get(self, endpoint: str, params: dict | None = None, max_retries: int = 3):

        if params is None:
            params = {}

        params["token"] = self.api_key

        url = f"{self.base_url}{endpoint}"

        for attempt in range(1, max_retries + 1):
            response = self.session.get(
                url=url,
                params=params,
                timeout=REQUEST_TIMEOUT,
            )

            if response.status_code == 429:
                import time
                retry_after = int(response.headers.get("Retry-After", 2 * attempt))
                print(f"  ⚠️ Rate limit hit (429). Retrying in {retry_after}s (Attempt {attempt}/{max_retries})...")
                time.sleep(retry_after)
                continue

            response.raise_for_status()
            return response.json()