"""
Compute Fundamental Features for a Single Company

Usage:
    .venv/bin/python -m scripts.compute_company_fundamental_features [SYMBOL]
    (defaults to TCS if no symbol provided)
"""

import sys
import time
from backend.database.connection import get_connection
from backend.features.fundamental.engine import FundamentalFeatureEngine
from backend.features.fundamental.feature_loader import FundamentalFeatureLoader


def compute_for_company(symbol: str = "TCS"):
    symbol = symbol.strip().upper()

    print("=" * 70)
    print(f"Computing Fundamental Features for {symbol}")
    print("=" * 70)

    connection = get_connection()
    loader = FundamentalFeatureLoader(connection)

    try:
        company_id = loader.get_company_id(symbol)

        # 1. Fetch raw financial statement records & price history
        df_inc, df_bal, df_cf, df_prices = loader.fetch_financial_statements(company_id=company_id)

        if df_inc.empty:
            print(f"❌ No financial statement records found for {symbol}.")
            return

        print(f"Statements retrieved from DB        : {len(df_inc)} P&L, {len(df_bal)} BS, {len(df_cf)} CF, {len(df_prices)} Prices")

        # 2. Compute 54 fundamental features using Vectorized Engine
        start_t = time.time()
        features_df = FundamentalFeatureEngine.compute_all_features(
            df_income=df_inc,
            df_balance=df_bal,
            df_cashflow=df_cf,
            df_prices=df_prices,
            calculation_version="v1"
        )
        calc_t = time.time() - start_t

        print(f"Features computed in                : {calc_t * 1000:.2f} ms")

        # 3. Save to fundamental_features table in PostgreSQL
        saved_count = loader.save_features(company_id=company_id, features_df=features_df, mode="upsert")
        loader.commit()

        q_count = len(features_df[features_df["period_type"] == "quarterly"])
        a_count = len(features_df[features_df["period_type"] == "annual"])

        print(f"Rows stored in fundamental_features : {saved_count} ({q_count} Quarterly, {a_count} Annual)")
        print("✓ Fundamental features computed and stored successfully.")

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
