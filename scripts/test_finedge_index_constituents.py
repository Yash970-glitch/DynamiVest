"""
Check FinEdge Index Master constituents for selected indexes.
"""

from backend.config.settings import FINEDGE_API_KEY
from backend.providers.finedge.client import FinEdgeClient


TARGET_SYMBOLS = {
    "NIF50": "NIFTY 50",
    "NIFIT": "NIFTY IT",
}


def main():

    print("=" * 70)
    print("FinEdge - Index Constituents Test")
    print("=" * 70)

    client = FinEdgeClient(FINEDGE_API_KEY)

    indexes = client.get(
        endpoint="/index/master",
        params={},
    )

    if not isinstance(indexes, list):
        raise TypeError(
            f"Expected list, got {type(indexes).__name__}"
        )

    for symbol, expected_name in TARGET_SYMBOLS.items():

        print()
        print(f"{expected_name} ({symbol})")
        print("-" * 70)

        matches = [
            index
            for index in indexes
            if index.get("index_symbol") == symbol
        ]

        if not matches:
            print("❌ Index not found")
            continue

        index = matches[0]

        print(f"Index name : {index.get('index_name')}")
        print(f"Type       : {index.get('index_type')}")
        print(f"Sub-type   : {index.get('index_sub_type')}")
        print(f"Exchange   : {index.get('exchange')}")

        constituents = index.get("constituents")

        print("\nConstituents:")

        if constituents is None:
            print("    None")
        elif isinstance(constituents, list):
            print(f"    Count: {len(constituents)}")

            for constituent in constituents:
                print(f"    {constituent}")
        else:
            print(f"    {constituents}")

    print()
    print("=" * 70)
    print("Constituent test complete")
    print("=" * 70)


if __name__ == "__main__":
    main()