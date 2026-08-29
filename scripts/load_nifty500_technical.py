"""
Load 5 years of daily technical price history for all companies.

Flow:
    companies table
        ↓
    symbols retrieved dynamically
        ↓
    FinEdge Historical Adjusted Price API
        ↓
    TechnicalPipeline
        ↓
    price_history
"""

import time
from datetime import datetime

from backend.config.settings import FINEDGE_API_KEY
from backend.database.connection import get_connection
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.prices import PriceAPI
from backend.etl.loaders.technical_loader import TechnicalLoader
from backend.etl.pipelines.technical_pipeline import TechnicalPipeline


# --------------------------------------------------
# FinEdge rate limiting
# --------------------------------------------------

REQUESTS_PER_MINUTE = 240
REQUEST_INTERVAL = 60 / REQUESTS_PER_MINUTE


# --------------------------------------------------
# Historical range
# --------------------------------------------------

def get_historical_range():

    current_year = datetime.now().year

    from_year = current_year - 5
    to_year = current_year

    return from_year, to_year


# --------------------------------------------------
# Retrieve companies dynamically
# --------------------------------------------------

def fetch_symbols_from_db():

    connection = get_connection()
    cursor = connection.cursor()

    try:

        cursor.execute(
            """
            SELECT symbol
            FROM companies
            WHERE symbol IS NOT NULL
            ORDER BY symbol;
            """
        )

        rows = cursor.fetchall()

        return [row[0] for row in rows]

    finally:

        cursor.close()
        connection.close()


# --------------------------------------------------
# Main
# --------------------------------------------------

def main():

    print("=" * 70)
    print("DynamiVest - Nifty 500 Technical Data Loader")
    print("=" * 70)

    from_year, to_year = get_historical_range()

    symbols = fetch_symbols_from_db()

    print(f"Companies retrieved : {len(symbols)}")
    print(f"Historical range    : {from_year} - {to_year}")
    print("Frequency           : Daily")
    print(f"Rate limit          : {REQUESTS_PER_MINUTE} requests/minute")
    print()

    if not symbols:

        print("⚠️ No companies found in companies table.")
        return

    # --------------------------------------------------
    # FinEdge infrastructure
    # --------------------------------------------------

    client = FinEdgeClient(FINEDGE_API_KEY)

    price_api = PriceAPI(client)

    successful = []
    failed = []

    total = len(symbols)

    # --------------------------------------------------
    # Process companies
    # --------------------------------------------------

    for index, symbol in enumerate(symbols, start=1):

        print(
            f"[{index}/{total}] "
            f"Loading technical history for {symbol}..."
        )

        connection = get_connection()
        loader = TechnicalLoader(connection)

        try:

            pipeline = TechnicalPipeline(
                technical_api=price_api,
                loader=loader,
            )

            records = pipeline.load_daily_history(
                symbol=symbol,
                from_year=from_year,
                to_year=to_year,
            )

            successful.append(symbol)

            print(
                f"    ✓ {symbol} loaded "
                f"({len(records)} valid daily records)"
            )

        except Exception as error:

            connection.rollback()

            failed.append(
                {
                    "symbol": symbol,
                    "error": str(error),
                }
            )

            print(f"    ✗ {symbol} failed")
            print(f"      Error: {error}")

        finally:

            loader.close()
            connection.close()

        # --------------------------------------------------
        # Rate limiting
        # --------------------------------------------------

        if index < total:

            # One company requires one historical-price API call.
            time.sleep(REQUEST_INTERVAL)

    # --------------------------------------------------
    # Summary
    # --------------------------------------------------

    print()
    print("=" * 70)
    print("Nifty 500 Technical Loading Complete")
    print("=" * 70)

    print(f"Total companies : {total}")
    print(f"Successful      : {len(successful)}")
    print(f"Failed          : {len(failed)}")

    if failed:

        print()
        print("Failed companies:")
        print("-" * 70)

        for item in failed:

            print(
                f"{item['symbol']}: "
                f"{item['error']}"
            )

    else:

        print()
        print("✓ All technical data loaded successfully.")


if __name__ == "__main__":
    main()