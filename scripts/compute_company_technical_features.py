"""
Compute Technical Features for a Single Company

Usage:
    .venv/bin/python -m scripts.compute_company_technical_features [SYMBOL]
    (defaults to TCS if no symbol provided)
"""

import sys
import time
from backend.database.connection import get_connection
from backend.features.technical.engine import TechnicalFeatureEngine
from backend.features.technical.feature_loader import TechnicalFeatureLoader


def compute_for_company(symbol: str = "TCS", timeframe: str = "1d"):
    symbol = symbol.strip().upper()

    print("=" * 70)
    print(f"Computing Technical Features for {symbol} (Timeframe: {timeframe})")
    print("=" * 70)

    connection = get_connection()
    loader = TechnicalFeatureLoader(connection)

    try:
        company_id = loader.get_company_id(symbol)

        # 1. Fetch OHLCV price history from price_history table
        df_price = loader.fetch_price_history(company_id=company_id, timeframe=timeframe)

        if df_price.empty:
            print(f"❌ No price history found for {symbol} ({timeframe}) in price_history table.")
            return

        print(f"Candles retrieved from price_history : {len(df_price):,}")
        print(f"Date range                           : {df_price['candle_datetime'].iloc[0]} to {df_price['candle_datetime'].iloc[-1]}")

        # 2. Compute 14 technical features using Vectorized Engine
        start_t = time.time()
        features_df = TechnicalFeatureEngine.compute_features(df_price, calculation_version="v1")
        calc_t = time.time() - start_t

        print(f"Features computed in                 : {calc_t * 1000:.2f} ms")

        # 3. Save to technical_features table in PostgreSQL
        saved_count = loader.save_features(company_id=company_id, features_df=features_df, timeframe=timeframe)
        loader.commit()

        print(f"Rows stored in technical_features    : {saved_count:,}")
        print("✓ Technical features computed and stored successfully.")

    except Exception as e:
        loader.rollback()
        print(f"❌ Error: {e}")
        raise

    finally:
        loader.close()
        connection.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "TCS"
    compute_for_company(symbol)


if __name__ == "__main__":
    main()
