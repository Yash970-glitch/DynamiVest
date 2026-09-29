"""
Compute Fundamental Features for All Nifty 500 Companies

Extracts financial statements from PostgreSQL (income_statement, balance_sheet, cash_flow_statement),
computes all 32 fundamental features (Growth, Profitability, Financial Strength, Cash Flow, Efficiency),
and batch-persists them to fundamental_features table.

Usage:
    .venv/bin/python -m scripts.compute_nifty500_fundamental_features
"""

import time
from backend.database.connection import get_connection
from backend.features.fundamental.engine import FundamentalFeatureEngine
from backend.features.fundamental.feature_loader import FundamentalFeatureLoader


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
    print("=" * 75)
    print("DynamiVest - Nifty 500 Fundamental Feature Store Batch Engine")
    print("=" * 75)

    companies = fetch_all_companies()
    print(f"Total Companies to Process : {len(companies)}")
    print("Features per Statement     : 54 Features across 7 Groups (v1)")
    print("Period Types               : Quarterly (QoQ, YoY, TTM) & Annual")
    print("Source of Truth            : income_statement, balance_sheet, cash_flow_statement, price_history")
    print()

    conn = get_connection()
    loader = FundamentalFeatureLoader(conn)

    total_statements = 0
    total_features_saved = 0
    successful = []
    failed = []

    start_time = time.time()

    for idx, (company_id, symbol) in enumerate(companies, 1):
        try:
            df_inc, df_bal, df_cf, df_prices = loader.fetch_financial_statements(company_id=company_id)

            if df_inc.empty:
                print(f"[{idx:>3}/{len(companies)}] ⚠️ {symbol}: No financial statement records found.")
                continue

            features_df = FundamentalFeatureEngine.compute_all_features(
                df_income=df_inc,
                df_balance=df_bal,
                df_cashflow=df_cf,
                df_prices=df_prices,
                calculation_version="v1"
            )

            saved = loader.save_features(company_id=company_id, features_df=features_df, mode="upsert")
            loader.commit()

            total_statements += len(df_inc)
            total_features_saved += saved
            successful.append(symbol)

            if idx % 50 == 0 or idx == len(companies):
                print(f"[{idx:>3}/{len(companies)}] Processed {len(successful)} companies ({total_features_saved:,} fundamental feature rows saved)...")

        except Exception as e:
            loader.rollback()
            failed.append({"symbol": symbol, "error": str(e)})
            print(f"[{idx:>3}/{len(companies)}] ❌ {symbol} failed: {e}")

    loader.close()
    conn.close()

    elapsed = time.time() - start_time

    print()
    print("=" * 75)
    print("Batch Fundamental Feature Store Generation Complete")
    print("=" * 75)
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
        print("\n✓ All company fundamental features computed and saved successfully.")


if __name__ == "__main__":
    main()
