"""
Debug FinEdge Index Historical Price API
using documented parameter variations.
"""

from backend.config.settings import (
    FINEDGE_API_KEY,
    FINEDGE_BASE_URL,
    REQUEST_TIMEOUT,
)

import requests


TESTS = [
    {
        "name": "ISO dates",
        "params": {
            "index_symbol": "NIF50",
            "from_date": "2021-01-01",
            "to_date": "2026-08-29",
        },
    },
    {
        "name": "Year dates",
        "params": {
            "index_symbol": "NIF50",
            "from_date": "2021",
            "to_date": "2026",
        },
    },
    {
        "name": "DD-MM-YYYY",
        "params": {
            "index_symbol": "NIF50",
            "from_date": "01-01-2021",
            "to_date": "29-08-2026",
        },
    },
]


def main():

    endpoint = "/index/market-price/history"
    url = f"{FINEDGE_BASE_URL}{endpoint}"

    print("=" * 70)
    print("FinEdge Index Historical Price Parameter Test")
    print("=" * 70)

    for test in TESTS:

        params = {
            **test["params"],
            "token": FINEDGE_API_KEY,
        }

        print()
        print("-" * 70)
        print(test["name"])
        print("-" * 70)

        response = requests.get(
            url=url,
            params=params,
            headers={
                "Accept": "application/json",
            },
            timeout=REQUEST_TIMEOUT,
        )

        print("HTTP status :", response.status_code)
        print("Content-Type:", response.headers.get("Content-Type"))
        print("Length      :", len(response.text))
        print("Body        :", repr(response.text[:500]))

    print()
    print("=" * 70)
    print("Test complete")
    print("=" * 70)


if __name__ == "__main__":
    main()