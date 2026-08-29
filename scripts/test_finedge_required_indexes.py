"""
Check whether FinEdge provides the indexes required by DynamiVest.
"""

from backend.config.settings import FINEDGE_API_KEY
from backend.providers.finedge.client import FinEdgeClient


TARGET_INDEXES = [
    "Nifty 50",
    "Nifty 500",
    "Nifty IT",
    "Nifty Pharma",
    "Nifty Auto",
    "Nifty FMCG",
    "Nifty Metal",
    "Nifty Realty",
    "Nifty Energy",
    "Nifty Financial Services",
    "Nifty Bank",
    "Sensex",
    "India VIX",
]


def main():

    print("=" * 70)
    print("FinEdge - DynamiVest Required Index Check")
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

    print(f"\nTotal indexes provided by FinEdge: {len(indexes)}\n")

    for target in TARGET_INDEXES:

        matches = [
            index
            for index in indexes
            if target.lower() in index.get(
                "index_name", ""
            ).lower()
        ]

        print(f"{target}:")

        if not matches:
            print("    ❌ Not found")
            continue

        for index in matches:

            print(
                f"    ✓ {index.get('index_name')}"
            )
            print(
                f"      Symbol    : "
                f"{index.get('index_symbol')}"
            )
            print(
                f"      Type      : "
                f"{index.get('index_type')}"
            )
            print(
                f"      Sub-type  : "
                f"{index.get('index_sub_type')}"
            )
            print(
                f"      Exchange  : "
                f"{index.get('exchange')}"
            )

    print("\n" + "=" * 70)
    print("Index availability check complete")
    print("=" * 70)


if __name__ == "__main__":
    main()