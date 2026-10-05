#!/usr/bin/env python3
"""
Incremental Market Index Price Updater

Fetches latest daily historical candles for all market indices up to date:
- Checks the latest stored candle_datetime in index_price_history for each index.
- Only fetches and saves candles strictly AFTER the stored date.
- Zero duplicate records inserted.
- Supports both Indian market indices and global macro assets.
"""

import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.database.connection import get_connection
from backend.etl.loaders.index_price_loader import IndexPriceLoader
from backend.etl.transform import Transformer
from backend.providers.yahoo.index import YahooIndexAPI


def get_all_indexes(cursor):
    """Retrieve all market indexes configured in database."""
    cursor.execute("""
        SELECT index_id, index_symbol, index_name, index_type
        FROM market_indexes
        ORDER BY index_id;
    """)
    return cursor.fetchall()


def get_stored_max_datetime(cursor, index_id: int):
    """Retrieve the maximum stored candle_datetime for a specific index."""
    cursor.execute("""
        SELECT MAX(candle_datetime)
        FROM index_price_history
        WHERE index_id = %s AND timeframe = '1d';
    """, (index_id,))
    row = cursor.fetchone()
    return row[0] if row and row[0] is not None else None


def update_market_index_prices():
    print("=" * 86)
    print("DYNAMIVEST - INCREMENTAL MARKET INDEX PRICE UPDATER")
    print("=" * 86)

    conn = get_connection()
    yahoo_api = YahooIndexAPI()
    transformer = Transformer()

    try:
        cur = conn.cursor()
        indexes = get_all_indexes(cur)
        print(f"Total Indexes in Database : {len(indexes)}")
        print(f"Update Mode                : Strictly Incremental (Zero Duplicates)")
        print(f"Current System Time        : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

        total_new_candles = 0
        updated_indexes = 0
        already_current = 0
        failed_indexes = []

        for idx_id, symbol, name, idx_type in indexes:
            ticker = yahoo_api.get_yahoo_ticker(symbol)
            if not ticker:
                print(f"⚠️  {symbol:<12} ({name:<26}) → Skipped (No Yahoo ticker mapping)")
                continue

            max_dt = get_stored_max_datetime(cur, idx_id)

            if max_dt is not None:
                stored_date_str = max_dt.strftime("%Y-%m-%d")
                # Request starting from stored date to get any new subsequent sessions
                start_str = (max_dt.date() - timedelta(days=1)).strftime("%Y-%m-%d")
                print(f"Checking {symbol:<12} ({name:<26}) | Stored Max: {stored_date_str}...", end="", flush=True)

                try:
                    raw_df = yahoo_api.get_historical_index_prices(
                        index_symbol=symbol,
                        range_period=None,
                        start=start_str,
                    )
                except Exception as e:
                    print(f" ✗ Error: {e}")
                    failed_indexes.append((symbol, str(e)))
                    continue
            else:
                print(f"Bootstrapping {symbol:<12} ({name:<26}) | No stored data (5y load)...", end="", flush=True)
                try:
                    raw_df = yahoo_api.get_historical_index_prices(
                        index_symbol=symbol,
                        range_period="5y",
                    )
                except Exception as e:
                    print(f" ✗ Error: {e}")
                    failed_indexes.append((symbol, str(e)))
                    continue

            if raw_df is None or raw_df.empty:
                print(" ✓ Already up to date (0 new)")
                already_current += 1
                time.sleep(0.3)
                continue

            records = transformer.transform_yahoo_index_price(raw_df)

            # Strictly filter out records that are already stored (candle_datetime <= max_dt)
            if max_dt is not None:
                max_date = max_dt.date() if hasattr(max_dt, "date") else pd.to_datetime(max_dt).date()
                new_records = [
                    r for r in records
                    if pd.to_datetime(r["candle_datetime"]).date() > max_date
                ]
            else:
                new_records = records

            if not new_records:
                print(" ✓ Already up to date (0 new)")
                already_current += 1
                time.sleep(0.3)
                continue

            # Save strictly new records
            loader = IndexPriceLoader(conn)
            try:
                loader.save_index_prices(
                    index_symbol=symbol,
                    records=new_records,
                    provider_name="Yahoo Finance",
                    timeframe="1d",
                )
                conn.commit()

                latest_candle_str = str(max(r["candle_datetime"] for r in new_records))[:10]
                print(f" ✓ Added {len(new_records):>2} new candles (now: {latest_candle_str})")
                total_new_candles += len(new_records)
                updated_indexes += 1

            except Exception as e:
                conn.rollback()
                print(f" ✗ Database Save Error: {e}")
                failed_indexes.append((symbol, str(e)))

            time.sleep(0.4)

        print("\n" + "=" * 86)
        print("INCREMENTAL UPDATE SUMMARY")
        print("=" * 86)
        print(f"Total New Candles Loaded   : {total_new_candles}")
        print(f"Indexes Updated            : {updated_indexes}")
        print(f"Indexes Already Up To Date : {already_current}")
        print(f"Failed Indexes             : {len(failed_indexes)}")

        if failed_indexes:
            print("\nFailed Index Errors:")
            for s, err in failed_indexes:
                print(f"  • {s}: {err}")
        else:
            print("\n✓ All market index prices are now synchronized and up to date.")
        print("=" * 86)

    finally:
        conn.close()


if __name__ == "__main__":
    update_market_index_prices()
