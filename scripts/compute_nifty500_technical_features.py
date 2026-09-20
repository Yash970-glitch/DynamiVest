"""
Compute Technical Features for All Nifty 500 Companies

Extracts OHLCV from price_history table, computes all 14 technical features,
and bulk-persists them to the technical_features table in PostgreSQL.

Usage:
    .venv/bin/python -m scripts.compute_nifty500_technical_features
"""

import time
from backend.database.connection import get_connection
from backend.features.technical.engine import TechnicalFeatureEngine
from backend.features.technical.feature_loader import TechnicalFeatureLoader


def fetch_all_companies():
    """Retrieve all company_id and symbol pairs from companies table."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT company_id, symbol FROM companies ORDER BY symbol ASC;")
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


def main():
    print("=" * 70)
    print("DynamiVest - Nifty 500 Technical Feature Store Batch Engine")
    print("=" * 70)

    companies = fetch_all_companies()
    print(f"Total Companies to Process : {len(companies)}")
    print("Features per Candle        : 14 Scale-Invariant Features (v1)")
    print("Timeframe                  : 1d")
    print("Source of Truth            : price_history table")
    print()

    conn = get_connection()
    loader = TechnicalFeatureLoader(conn)

    total_candles = 0
    total_features_saved = 0
    successful = []
    failed = []

    start_time = time.time()

    for idx, (company_id, symbol) in enumerate(companies, 1):
        try:
            df_price = loader.fetch_price_history(company_id=company_id, timeframe="1d")

            if df_price.empty:
                print(f"[{idx}/{len(companies)}] ⚠️ {symbol}: No price history found.")
                continue

            features_df = TechnicalFeatureEngine.compute_features(df_price, calculation_version="v1")
            saved = loader.save_features(company_id=company_id, features_df=features_df, timeframe="1d")
            loader.commit()

            total_candles += len(df_price)
            total_features_saved += saved
            successful.append(symbol)

            if idx % 25 == 0 or idx == len(companies):
                print(f"[{idx:>3}/{len(companies)}] Processed {len(successful)} companies ({total_features_saved:,} feature rows saved)...")

        except Exception as e:
            loader.rollback()
            failed.append({"symbol": symbol, "error": str(e)})
            print(f"[{idx}/{len(companies)}] ❌ {symbol} failed: {e}")

    loader.close()
    conn.close()

    elapsed = time.time() - start_time

    print()
    print("=" * 70)
    print("Batch Technical Feature Store Generation Complete")
    print("=" * 70)
    print(f"Total Companies Processed : {len(companies)}")
    print(f"Successful                : {len(successful)}")
    print(f"Failed                    : {len(failed)}")
    print(f"Total Feature Rows Saved  : {total_features_saved:,}")
    print(f"Execution Time            : {elapsed:.2f} seconds ({elapsed/60:.2f} minutes)")

    if failed:
        print()
        print("Failed Companies:")
        for item in failed:
            print(f"  - {item['symbol']}: {item['error']}")
    else:
        print("\n✓ All company technical features computed and saved successfully.")


if __name__ == "__main__":
    main()
