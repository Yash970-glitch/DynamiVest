"""
Load the full NSE equity universe (series EQ) into the database.

Flow:
    NSE EQUITY_L.csv (data/nse_equity_l.csv)
        ↓
    data/nse_all_symbols.txt (EQ series only)
        ↓
    net-new symbols (not yet in companies)
        ↓
    CompanyPipeline → TechnicalPipeline → FinancialPipeline
    (standalone + consolidated, annual + quarterly)
        ↓
    PostgreSQL

Companies already in the database (the Nifty 500) only get the
consolidated statements, since they already have prices and standalone
statements.

A new symbol costs 14 FinEdge calls (profile, prices, 3 statements for
each of the 4 basis/period combinations); an existing one costs 6. Progress is written to data/nse_universe_progress.json after
every symbol, so the script can be stopped and re-run without refetching.

Usage:
    .venv/bin/python -m scripts.load_nse_universe [--limit N]
"""

import argparse
import csv
import json
import time
from datetime import datetime
from pathlib import Path

from curl_cffi import requests as curl_requests

from backend.config.settings import FINEDGE_API_KEY
from backend.database.connection import get_connection
from backend.etl.loaders.technical_loader import TechnicalLoader
from backend.etl.pipelines.company_pipeline import CompanyPipeline
from backend.etl.pipelines.financial_pipeline import FinancialPipeline
from backend.etl.pipelines.technical_pipeline import TechnicalPipeline
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.company import CompanyAPI
from backend.providers.finedge.financials import FinancialAPI
from backend.providers.finedge.prices import PriceAPI


# FinEdge limit: 300 calls/minute. Keep a safety margin.
REQUESTS_PER_MINUTE = 240
REQUEST_INTERVAL = 60 / REQUESTS_PER_MINUTE

NSE_EQUITY_CSV = Path("data/nse_equity_l.csv")
SYMBOL_FILE = Path("data/nse_all_symbols.txt")
PROGRESS_FILE = Path("data/nse_universe_progress.json")

# (state key, statement basis, period). Standalone keeps the original
# "annual"/"quarterly" keys so earlier progress files stay valid.
FINANCIAL_STAGES = [
    ("annual", "standalone", "annual"),
    ("quarterly", "standalone", "quarterly"),
    ("annual_consolidated", "consolidated", "annual"),
    ("quarterly_consolidated", "consolidated", "quarterly"),
]
STAGE_KEYS = ["company", "prices"] + [key for key, _, _ in FINANCIAL_STAGES]

NSE_HOME = "https://www.nseindia.com/"
NSE_EQUITY_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"


class RateLimitedClient(FinEdgeClient):
    """FinEdge client that spaces every call at least REQUEST_INTERVAL apart."""

    def __init__(self, api_key: str):
        super().__init__(api_key)
        self._last_call = 0.0

    def get(self, endpoint: str, params: dict | None = None, max_retries: int = 3):
        wait = self._last_call + REQUEST_INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            return super().get(endpoint, params=params, max_retries=max_retries)
        finally:
            self._last_call = time.monotonic()


# --------------------------------------------------
# Stage 1: universe discovery
# --------------------------------------------------

def download_nse_equity_list():
    """NSE blocks plain requests; prime a browser-like session on the home page."""
    session = curl_requests.Session(impersonate="chrome")
    session.get(NSE_HOME, timeout=20)
    response = session.get(NSE_EQUITY_URL, timeout=30)
    response.raise_for_status()
    NSE_EQUITY_CSV.write_text(response.text, encoding="utf-8")


def build_symbol_file():
    if not NSE_EQUITY_CSV.exists():
        download_nse_equity_list()

    with NSE_EQUITY_CSV.open(encoding="utf-8") as file:
        rows = [
            {key.strip(): (value or "").strip() for key, value in row.items()}
            for row in csv.DictReader(file)
        ]

    symbols = [row["SYMBOL"] for row in rows if row.get("SERIES") == "EQ"]
    symbols = list(dict.fromkeys(symbols))

    SYMBOL_FILE.write_text("\n".join(symbols) + "\n", encoding="utf-8")
    return symbols


def fetch_existing_symbols():
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT symbol FROM companies WHERE symbol IS NOT NULL;")
        return {row[0] for row in cursor.fetchall()}
    finally:
        cursor.close()
        connection.close()


def load_progress():
    if PROGRESS_FILE.exists():
        return json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    return {}


def save_progress(progress):
    PROGRESS_FILE.write_text(json.dumps(progress, indent=1), encoding="utf-8")


# --------------------------------------------------
# Stages 2-4: per-symbol ingestion
# --------------------------------------------------

def ingest_symbol(symbol, state, company_pipeline, price_api, financial_pipeline, from_year, to_year):
    """Run each stage not yet marked done. Returns the updated state dict."""

    if state.get("company") != "ok":
        company_pipeline.run(symbol)
        state["company"] = "ok"

    if state.get("prices") not in ("ok", "empty"):
        connection = get_connection()
        loader = TechnicalLoader(connection)
        try:
            records = TechnicalPipeline(technical_api=price_api, loader=loader).load_daily_history(
                symbol=symbol,
                from_year=from_year,
                to_year=to_year,
            )
            state["prices"] = "ok"
            state["price_rows"] = len(records)
        except ValueError:
            # No valid price records (e.g. suspended or just listed).
            connection.rollback()
            state["prices"] = "empty"
        finally:
            loader.close()
            connection.close()

    for key, basis, period in FINANCIAL_STAGES:
        if key in state:
            continue
        try:
            financial_pipeline.run(
                symbol=symbol, period=period, min_year=from_year, max_year=to_year, basis=basis
            )
            state[key] = "ok"
        except Exception as error:
            # Recent listings have no filings for a period, and companies
            # without subsidiaries publish no consolidated statements.
            state[key] = f"error: {error}"[:200]

    return state


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="Process at most N symbols")
    args = parser.parse_args()

    print("=" * 70)
    print("DynamiVest - NSE Equity Universe Loader")
    print("=" * 70)

    universe = build_symbol_file()
    existing = fetch_existing_symbols()
    progress = load_progress()

    # Companies loaded before this script only need consolidated statements.
    for symbol in existing:
        progress.setdefault(
            symbol,
            {"company": "ok", "prices": "ok", "annual": "ok", "quarterly": "ok", "preexisting": True},
        )

    def is_pending(symbol):
        state = progress.get(symbol, {})
        if state.get("attempts", 0) >= 3:
            return False
        return any(key not in state for key in STAGE_KEYS)

    # New symbols first, then the consolidated backfill for existing ones.
    new_symbols = [symbol for symbol in universe if not progress.get(symbol, {}).get("preexisting")]
    old_symbols = sorted(symbol for symbol in progress if progress[symbol].get("preexisting"))
    pending = [symbol for symbol in new_symbols + old_symbols if is_pending(symbol)]
    if args.limit:
        pending = pending[: args.limit]

    current_year = datetime.now().year
    from_year, to_year = current_year - 5, current_year

    print(f"NSE EQ symbols      : {len(universe)}")
    print(f"Already in database : {len(existing & set(universe))} (+{len(existing - set(universe))} not in EQ list)")
    print(f"To process now      : {len(pending)}")
    print(f"Rate limit          : {REQUESTS_PER_MINUTE} requests/minute")
    print()

    client = RateLimitedClient(FINEDGE_API_KEY)
    company_pipeline = CompanyPipeline(CompanyAPI(client))
    price_api = PriceAPI(client)
    financial_pipeline = FinancialPipeline(FinancialAPI(client))

    start_time = time.time()
    total = len(pending)

    for index, symbol in enumerate(pending, start=1):
        state = progress.get(symbol, {})
        try:
            state = ingest_symbol(
                symbol, state, company_pipeline, price_api, financial_pipeline, from_year, to_year
            )
            state.pop("error", None)
            print(
                f"[{index}/{total}] ✓ {symbol} prices={state.get('prices')} "
                + " ".join(f"{key}={state.get(key, '')[:5]}" for key, _, _ in FINANCIAL_STAGES)
            )
        except Exception as error:
            state["error"] = str(error)[:200]
            state["attempts"] = state.get("attempts", 0) + 1
            # is_pending gives up on a symbol after three failed runs
            # (e.g. not covered by FinEdge).
            print(f"[{index}/{total}] ✗ {symbol}: {error}")

        progress[symbol] = state
        save_progress(progress)

        if index % 50 == 0:
            elapsed = time.time() - start_time
            remaining = elapsed / index * (total - index)
            print(f"    ... {elapsed / 60:.1f} min elapsed, ~{remaining / 60:.0f} min remaining")

    # --------------------------------------------------
    # Summary
    # --------------------------------------------------

    states = [progress[symbol] for symbol in progress]
    print()
    print("=" * 70)
    print("NSE Universe Loading Complete")
    print("=" * 70)
    print(f"Symbols tracked      : {len(states)}")
    print(f"Companies loaded     : {sum(s.get('company') == 'ok' for s in states)}")
    print(f"With price history   : {sum(s.get('prices') == 'ok' for s in states)}")
    for key, _, _ in FINANCIAL_STAGES:
        print(f"{key + ' ok':<21}: {sum(s.get(key) == 'ok' for s in states)}")
    print(f"Failed (company)     : {sum('error' in s and s.get('company') != 'ok' for s in states)}")
    print(f"Time elapsed         : {(time.time() - start_time) / 60:.1f} minutes")


if __name__ == "__main__":
    main()
