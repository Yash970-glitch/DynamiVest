"""
Load 5 years of daily historical price history for all loaded market indexes using Yahoo Finance.

Flow:
    market_indexes table in PostgreSQL
        ↓
    symbols retrieved dynamically
        ↓
    Yahoo Finance Chart API
        ↓
    IndexPricePipeline
        ↓
    index_price_history table in PostgreSQL
"""

import time
from backend.database.connection import get_connection
from backend.etl.loaders.index_price_loader import IndexPriceLoader
from backend.etl.pipelines.index_price_pipeline import IndexPricePipeline
from backend.providers.yahoo.index import YahooIndexAPI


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
    print("DynamiVest - 5-Year Yahoo Index Price Bulk Loader")
    print("=" * 70)

    loaded_indexes = fetch_loaded_indexes()
    print(f"Indexes in database : {len(loaded_indexes)}")
    print("Historical Range    : 5 Years")
    print("Provider            : Yahoo Finance")
    print()

    if not loaded_indexes:
        print("⚠️ No indexes found in market_indexes table.")
        return

    yahoo_api = YahooIndexAPI()
    successful = []
    failed = []
    total_candles_loaded = 0

    for idx_id, index_symbol, index_name in loaded_indexes:

        # Check if Yahoo ticker mapping exists
        ticker = yahoo_api.get_yahoo_ticker(index_symbol)
        if not ticker:
            print(f"⚠️ {index_symbol:<12} ({index_name:<30}) → Skipped (No Yahoo ticker mapping)")
            continue

        print(f"Loading 5-year price history for {index_symbol} ({ticker})...")

        connection = get_connection()
        loader = IndexPriceLoader(connection)

        try:
            pipeline = IndexPricePipeline(loader=loader, yahoo_index_api=yahoo_api)
            records = pipeline.run(index_symbol=index_symbol, range_period="5y")

            successful.append(index_symbol)
            total_candles_loaded += len(records)

            print(f"    ✓ {index_symbol:<12} ({index_name:<30}) → Loaded {len(records):>4} candles")

        except Exception as error:
            connection.rollback()
            failed.append({"symbol": index_symbol, "error": str(error)})
            print(f"    ✗ {index_symbol:<12} ({index_name:<30}) → Failed: {error}")

        finally:
            loader.close()
            connection.close()

        # Pacing pause between Yahoo requests
        time.sleep(0.5)

    print()
    print("=" * 70)
    print("Yahoo Index Price Loading Complete")
    print("=" * 70)
    print(f"Successful Indexes : {len(successful)}")
    print(f"Failed Indexes     : {len(failed)}")
    print(f"Total Candles      : {total_candles_loaded:,}")

    if failed:
        print()
        print("Failed Indexes:")
        print("-" * 70)
        for item in failed:
            print(f"{item['symbol']}: {item['error']}")
    else:
        print()
        print("✓ All mapped index prices loaded successfully.")


if __name__ == "__main__":
    main()
