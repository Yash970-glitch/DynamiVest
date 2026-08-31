"""
Bulk Loader: Nifty 500 Quarterly Financial Statements

Flow:
    companies table in PostgreSQL
        ↓
    symbols retrieved dynamically
        ↓
    FinEdge Financials API (period="quarterly")
        ↓
    FinancialPipeline
        ↓
    income_statement, balance_sheet, cash_flow_statement tables in PostgreSQL

Rate Limit:
    240 requests/minute (~0.25s pause per statement call)
    Historical Range: 2021 – 2026 (5 Years)
"""

import time
from backend.config.settings import FINEDGE_API_KEY
from backend.database.connection import get_connection
from backend.etl.pipelines.financial_pipeline import FinancialPipeline
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.financials import FinancialAPI


def fetch_all_symbols():
    """Retrieve all company symbols dynamically from companies table."""
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("SELECT symbol FROM companies ORDER BY symbol ASC;")
        rows = cursor.fetchall()
        return [r[0] for r in rows]
    finally:
        cursor.close()
        connection.close()


def main():

    print("=" * 70)
    print("DynamiVest - Nifty 500 Quarterly Financial Data Loader")
    print("=" * 70)

    symbols = fetch_all_symbols()

    print(f"Companies retrieved : {len(symbols)}")
    print("Period type         : Quarterly (Q1, Q2, Q3, Q4)")
    print("Historical range    : 2021 - 2026 (5 Years)")
    print("Rate limit          : 240 requests/minute")
    print()

    client = FinEdgeClient(FINEDGE_API_KEY)
    financial_api = FinancialAPI(client)
    pipeline = FinancialPipeline(financial_api)

    successful = []
    failed = []
    total_statements = {"income": 0, "balance": 0, "cashflow": 0}

    start_time = time.time()

    for idx, symbol in enumerate(symbols, 1):

        print(f"[{idx}/{len(symbols)}] Loading quarterly financials for {symbol}...")

        try:
            stats = pipeline.run(
                symbol=symbol,
                period="quarterly",
                min_year=2021,
                max_year=2026,
            )

            successful.append(symbol)
            total_statements["income"] += stats.get("income_statements", 0)
            total_statements["balance"] += stats.get("balance_sheets", 0)
            total_statements["cashflow"] += stats.get("cash_flows", 0)

            print(
                f"    ✓ {symbol} loaded "
                f"({stats.get('income_statements', 0)} P&L, "
                f"{stats.get('balance_sheets', 0)} BS, "
                f"{stats.get('cash_flows', 0)} CF)"
            )

        except Exception as error:
            failed.append({"symbol": symbol, "error": str(error)})
            print(f"    ✗ {symbol} failed: {error}")

        # Rate-limiting pause: 3 API calls per company, 0.25s per call = 0.75s per company
        time.sleep(0.75)

    elapsed_time = time.time() - start_time

    print()
    print("=" * 70)
    print("Nifty 500 Quarterly Financial Loading Complete")
    print("=" * 70)
    print(f"Total companies      : {len(symbols)}")
    print(f"Successful           : {len(successful)}")
    print(f"Failed               : {len(failed)}")
    print(f"Income Statements    : {total_statements['income']:,}")
    print(f"Balance Sheets       : {total_statements['balance']:,}")
    print(f"Cash Flow Statements : {total_statements['cashflow']:,}")
    print(f"Time Elapsed         : {elapsed_time/60:.2f} minutes")

    if failed:
        print()
        print("Failed Companies:")
        print("-" * 70)
        for item in failed:
            print(f"{item['symbol']}: {item['error']}")
    else:
        print()
        print("✓ All quarterly financial data loaded successfully.")


if __name__ == "__main__":
    main()
