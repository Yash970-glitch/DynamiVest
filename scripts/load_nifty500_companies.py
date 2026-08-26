"""
Load Nifty 500 companies into the company master database.

Flow:
    nifty500_symbols.txt
        ↓
    FinEdge Company API
        ↓
    Existing CompanyPipeline
        ↓
    PostgreSQL

The script is intentionally an orchestration layer.
It does not duplicate ETL logic.
"""

import time
from pathlib import Path

from backend.config.settings import FINEDGE_API_KEY
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.company import CompanyAPI
from backend.etl.pipelines.company_pipeline import CompanyPipeline


# FinEdge limit: 300 calls/minute.
# Keep a safety margin instead of operating exactly at the limit.
REQUESTS_PER_MINUTE = 240
REQUEST_INTERVAL = 60 / REQUESTS_PER_MINUTE

SYMBOL_FILE = Path("data/nifty500_symbols.txt")


def load_symbols():
    """Read and clean symbols from the Nifty 500 symbol file."""

    if not SYMBOL_FILE.exists():
        raise FileNotFoundError(
            f"Symbol file not found: {SYMBOL_FILE}"
        )

    symbols = []

    with SYMBOL_FILE.open("r", encoding="utf-8") as file:
        for line in file:
            symbol = line.strip()

            if symbol:
                symbols.append(symbol)

    # Remove accidental duplicates while preserving order.
    symbols = list(dict.fromkeys(symbols))

    return symbols


def main():

    print("=" * 60)
    print("DynamiVest - Nifty 500 Company Loader")
    print("=" * 60)

    symbols = load_symbols()

    print(f"Symbols loaded: {len(symbols)}")
    print(f"Rate limit: {REQUESTS_PER_MINUTE} requests/minute")
    print(f"Request interval: {REQUEST_INTERVAL:.3f} seconds")
    print()

    # Existing FinEdge infrastructure.
    client = FinEdgeClient(FINEDGE_API_KEY)
    company_api = CompanyAPI(client)
    pipeline = CompanyPipeline(company_api)

    successful = []
    failed = []

    total = len(symbols)

    for index, symbol in enumerate(symbols, start=1):

        print(f"[{index}/{total}] Processing {symbol}...")

        try:
            pipeline.run(symbol)

            successful.append(symbol)

            print(f"    ✓ {symbol} loaded successfully")

        except Exception as error:

            failed.append({
                "symbol": symbol,
                "error": str(error),
            })

            print(f"    ✗ {symbol} failed")
            print(f"      Error: {error}")

        # Do not wait after the final request.
        if index < total:
            time.sleep(REQUEST_INTERVAL)

    # --------------------------------------------------
    # Final summary
    # --------------------------------------------------

    print()
    print("=" * 60)
    print("Nifty 500 Company Loading Complete")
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
        print("✓ All companies loaded successfully.")


if __name__ == "__main__":
    main()