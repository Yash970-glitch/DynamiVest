"""
Load constituents for all loaded market indexes from FinEdge into index_constituents table.

Flow:
    market_indexes table in PostgreSQL
        ↓
    FinEdge Index Master (/index/master)
        ↓
    IndexConstituentLoader
        ↓
    index_constituents table in PostgreSQL
"""

from datetime import date
from backend.config.settings import FINEDGE_API_KEY
from backend.database.connection import get_connection
from backend.providers.finedge.client import FinEdgeClient
from backend.etl.loaders.index_constituent_loader import IndexConstituentLoader


def fetch_loaded_indexes():
    """Retrieve index symbols and names from market_indexes."""
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("SELECT index_id, index_symbol, index_name FROM market_indexes ORDER BY index_id;")
        rows = cursor.fetchall()
        return rows
    finally:
        cursor.close()
        connection.close()


def main():

    print("=" * 70)
    print("DynamiVest - FinEdge Index Constituents Bulk Loader")
    print("=" * 70)

    loaded_indexes = fetch_loaded_indexes()
    print(f"Indexes in database: {len(loaded_indexes)}")
    print()

    if not loaded_indexes:
        print("⚠️ No indexes found in market_indexes table. Please run index loader first.")
        return

    client = FinEdgeClient(FINEDGE_API_KEY)
    master_data = client.get(endpoint="/index/master")

    if not isinstance(master_data, list):
        raise TypeError(f"Expected list from /index/master, got {type(master_data).__name__}")

    # Build symbol -> index dict mapping from FinEdge master
    finedge_indexes = {
        item.get("index_symbol"): item
        for item in master_data
        if item.get("index_symbol")
    }

    connection = get_connection()
    loader = IndexConstituentLoader(connection)

    total_loaded_constituents = 0
    total_skipped_constituents = 0

    try:
        for idx_id, index_symbol, index_name in loaded_indexes:

            index_info = finedge_indexes.get(index_symbol)

            if not index_info:
                print(f"⚠️ {index_symbol} ({index_name}): Not found in FinEdge master")
                continue

            constituents = index_info.get("constituents")

            if not constituents or not isinstance(constituents, list):
                print(f"ℹ️ {index_symbol} ({index_name}): No constituents listed")
                continue

            success_cnt, skip_cnt = loader.save_constituents(
                index_symbol=index_symbol,
                constituent_symbols=constituents,
                effective_from=date.today(),
            )

            connection.commit()

            total_loaded_constituents += success_cnt
            total_skipped_constituents += skip_cnt

            print(
                f"    ✓ {index_symbol:<12} ({index_name:<30}) "
                f"→ Loaded: {success_cnt:>3} constituents | Skipped: {skip_cnt:>3}"
            )

        print()
        print("=" * 70)
        print("Index Constituents Loading Complete")
        print("=" * 70)
        print(f"Total Constituents Inserted : {total_loaded_constituents}")
        print(f"Total Constituents Skipped  : {total_skipped_constituents}")
        print("✓ All index constituents processed successfully.")

    except Exception:
        connection.rollback()
        raise

    finally:
        loader.close()
        connection.close()


if __name__ == "__main__":
    main()
