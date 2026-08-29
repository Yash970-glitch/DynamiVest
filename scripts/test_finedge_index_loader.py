"""
Test loading selected FinEdge indexes into market_indexes.
"""

from backend.config.settings import FINEDGE_API_KEY
from backend.database.connection import get_connection
from backend.providers.finedge.client import FinEdgeClient
from backend.etl.loaders.index_loader import IndexLoader


TARGET_SYMBOLS = {
    "NIF50",
    "NIF500",
    "NIFMID100",
    "NIFSMA100",
    "NIFIT",
    "NIFPHA",
    "NIFAUT",
    "NIFFMC",
    "NIFMET",
    "NIFREA",
    "NIFENE",
    "NIFFINSER",
    "NIFBAN",
    "NIFCONDUR",
    "NIFOILGAS",
    "NIFCHE",
    "NIFINF",
    "INDVIX",
    "SNSXSENSEX",
}


def main():

    print("=" * 70)
    print("FinEdge Index Master Loader Test")
    print("=" * 70)

    # --------------------------------------------------
    # Extract
    # --------------------------------------------------

    client = FinEdgeClient(FINEDGE_API_KEY)

    indexes = client.get(
        endpoint="/index/master",
        params={},
    )

    if not isinstance(indexes, list):
        raise TypeError(
            f"Expected list, got {type(indexes).__name__}"
        )

    selected_indexes = [
        index
        for index in indexes
        if index.get("index_symbol") in TARGET_SYMBOLS
    ]

    print(f"\nFinEdge indexes received : {len(indexes)}")
    print(f"Selected indexes         : {len(selected_indexes)}")

    if len(selected_indexes) != len(TARGET_SYMBOLS):

        found = {
            index.get("index_symbol")
            for index in selected_indexes
        }

        missing = sorted(TARGET_SYMBOLS - found)

        raise ValueError(
            f"Missing required indexes: {missing}"
        )

    # --------------------------------------------------
    # Load
    # --------------------------------------------------

    connection = get_connection()
    loader = IndexLoader(connection)

    try:

        for index in selected_indexes:

            loader.save(index)

            print(
                f"    ✓ {index['index_symbol']} "
                f"→ {index['index_name']}"
            )

        connection.commit()

        print()
        print("✓ Index master data loaded successfully.")

    except Exception:

        connection.rollback()
        raise

    finally:

        loader.close()
        connection.close()


if __name__ == "__main__":
    main()