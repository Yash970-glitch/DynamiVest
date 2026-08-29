"""
Test FinEdge historical index price API.

Test index:
    NIFTY 50 (NIF50)
"""

from backend.config.settings import FINEDGE_API_KEY
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.indexes import IndexAPI


def main():

    print("=" * 70)
    print("FinEdge NIFTY 50 Historical Price Test")
    print("=" * 70)

    client = FinEdgeClient(FINEDGE_API_KEY)

    index_api = IndexAPI(client)

    response = index_api.get_historical_price(
        index_symbol="NIF50",
        from_date="2021-01-01",
        to_date="2026-08-29",
    )

    print("\nResponse type:")
    print(type(response).__name__)

    if isinstance(response, list):

        print(f"\nNumber of records: {len(response)}")

        if response:

            print("\nFirst record:")
            print(response[0])

            print("\nLast record:")
            print(response[-1])

    elif isinstance(response, dict):

        print("\nResponse keys:")
        print(response.keys())

        print("\nResponse:")
        print(response)

    else:

        print("\nUnexpected response:")
        print(response)

    print("\n" + "=" * 70)
    print("Test complete")
    print("=" * 70)


if __name__ == "__main__":
    main()