"""
Load financial statements for all companies in the company master database.

Flow:
    companies table in PostgreSQL
        ↓
    symbols retrieved dynamically
        ↓
    FinEdge Financial API
        ↓
    FinancialPipeline
        ↓
    PostgreSQL (income_statement, balance_sheet, cash_flow_statement)
"""

import time
from backend.config.settings import FINEDGE_API_KEY
from backend.database.connection import get_connection
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.financials import FinancialAPI
from backend.etl.pipelines.financial_pipeline import FinancialPipeline


# FinEdge limit: 300 calls/minute.
# Keep a safety margin (240 calls/min => 0.25s per call, 3 calls per symbol => ~0.75s per company).
REQUESTS_PER_MINUTE = 240
REQUEST_INTERVAL = 60 / REQUESTS_PER_MINUTE


def fetch_symbols_from_db():
    """Retrieve symbols dynamically from the companies master table."""
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("SELECT symbol FROM companies ORDER BY symbol;")
        rows = cursor.fetchall()
        symbols = [row[0] for row in rows if row[0]]
        return symbols

    finally:
        cursor.close()
        connection.close()


def main():

    print("=" * 60)
    print("DynamiVest - Nifty 500 Financial Statement Bulk Loader")
    print("=" * 60)

    symbols = fetch_symbols_from_db()

    print(f"Symbols retrieved from database: {len(symbols)}")
    print(f"Rate limit: {REQUESTS_PER_MINUTE} requests/minute")
    print(f"Request interval: {REQUEST_INTERVAL:.3f} seconds")
    print()

    if not symbols:
        print("⚠️ No symbols found in the companies table. Aborting.")
        return

    # FinEdge Infrastructure
    client = FinEdgeClient(FINEDGE_API_KEY)
    financial_api = FinancialAPI(client)
    pipeline = FinancialPipeline(financial_api)

    successful = []
    failed = []

    total = len(symbols)

    for index, symbol in enumerate(symbols, start=1):

        print(f"[{index}/{total}] Processing financial statements for {symbol}...")

        try:
            pipeline.run(
                symbol=symbol,
                period="annual",
            )

            successful.append(symbol)
            print(f"    ✓ {symbol} loaded successfully")

        except Exception as error:

            failed.append({
                "symbol": symbol,
                "error": str(error),
            })

            print(f"    ✗ {symbol} failed")
            print(f"      Error: {error}")

        if index < total:
            time.sleep(REQUEST_INTERVAL * 3)

    # --------------------------------------------------
    # Summary Report
    # --------------------------------------------------

    print()
    print("=" * 60)
    print("Nifty 500 Financial Loading Complete")
    print("=" * 60)

    print(f"Total symbols : {total}")
    print(f"Successful    : {len(successful)}")
    print(f"Failed        : {len(failed)}")

    if failed:
        print()
        print("Failed symbols:")
        print("-" * 60)
        for item in failed:
            print(f"{item['symbol']}: {item['error']}")
    else:
        print()
        print("✓ All financial statements loaded successfully.")


if __name__ == "__main__":
    main()
