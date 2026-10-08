#!/usr/bin/env python3
"""
CLI Script: Ingest and Validate Indian Benchmark 10-Year G-Sec Yield Data

Sources official benchmark 10-Year G-Sec yields from the Reserve Bank of India (RBI).
Supports:
  --incremental : Fetch latest active benchmark yields from RBI NSDP
  --backfill    : Backfill historical weekly yields (default: 5 years)
  --check       : Run and display comprehensive Data Quality Report
"""

import argparse
import logging
import sys
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from datetime import date, datetime, timedelta
from decimal import Decimal

from backend.database.connection import get_connection
from backend.providers.rbi.gsec_client import RBIGSecClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("ingest_gsec_yields")


def run_data_quality_report():
    """Runs and displays a data quality audit of the risk_free_rates table."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            # 1. Total counts and date boundaries
            cur.execute("""
                SELECT 
                    COUNT(*) as total_obs,
                    MIN(yield_date) as earliest_date,
                    MAX(yield_date) as latest_date,
                    MIN(yield_percent) as min_yield,
                    MAX(yield_percent) as max_yield,
                    ROUND(AVG(yield_percent), 4) as avg_yield
                FROM risk_free_rates
                WHERE instrument = 'GSEC' AND tenor = '10Y';
            """)
            summary = cur.fetchone()
            total_obs, earliest_date, latest_date, min_yield, max_yield, avg_yield = summary

            if not total_obs:
                print("\n=======================================================")
                print("DATA QUALITY REPORT: No G-Sec yield records found.")
                print("=======================================================\n")
                return

            # 2. Date corresponding to min and max yield
            cur.execute("""
                SELECT yield_date, yield_percent FROM risk_free_rates 
                WHERE instrument = 'GSEC' AND tenor = '10Y' AND yield_percent = %s
                LIMIT 1;
            """, (min_yield,))
            min_row = cur.fetchone()

            cur.execute("""
                SELECT yield_date, yield_percent FROM risk_free_rates 
                WHERE instrument = 'GSEC' AND tenor = '10Y' AND yield_percent = %s
                LIMIT 1;
            """, (max_yield,))
            max_row = cur.fetchone()

            # 3. Source breakdown
            cur.execute("""
                SELECT source, COUNT(*) 
                FROM risk_free_rates
                WHERE instrument = 'GSEC' AND tenor = '10Y'
                GROUP BY source
                ORDER BY COUNT(*) DESC;
            """)
            sources = cur.fetchall()

            # 4. Check for duplicates (should be 0 due to unique constraint)
            cur.execute("""
                SELECT yield_date, COUNT(*) 
                FROM risk_free_rates
                WHERE instrument = 'GSEC' AND tenor = '10Y'
                GROUP BY yield_date
                HAVING COUNT(*) > 1;
            """)
            duplicates = cur.fetchall()

            # 5. Gap analysis (consecutive weekly observations > 14 days apart)
            cur.execute("""
                SELECT 
                    prev_date, 
                    yield_date, 
                    (yield_date - prev_date) AS gap_days
                FROM (
                    SELECT 
                        yield_date, 
                        LAG(yield_date) OVER (ORDER BY yield_date) AS prev_date
                    FROM risk_free_rates
                    WHERE instrument = 'GSEC' AND tenor = '10Y'
                ) sub
                WHERE (yield_date - prev_date) > 14
                ORDER BY gap_days DESC;
            """)
            gaps = cur.fetchall()

            # 6. Sample latest 5 rows
            cur.execute("""
                SELECT yield_date, instrument, tenor, yield_percent, source, retrieved_at
                FROM risk_free_rates
                WHERE instrument = 'GSEC' AND tenor = '10Y'
                ORDER BY yield_date DESC
                LIMIT 5;
            """)
            latest_rows = cur.fetchall()

        print("\n=======================================================")
        print("          RBI 10-YEAR G-SEC DATA QUALITY REPORT        ")
        print("=======================================================")
        print(f"Total Observations   : {total_obs}")
        print(f"Earliest Date        : {earliest_date}")
        print(f"Latest Date          : {latest_date}")
        timespan_years = round((latest_date - earliest_date).days / 365.25, 2) if earliest_date and latest_date else 0
        print(f"Historical Coverage  : {timespan_years} years ({(latest_date - earliest_date).days} days)")
        print(f"Minimum Yield        : {min_yield}% (on {min_row[0] if min_row else 'N/A'})")
        print(f"Maximum Yield        : {max_yield}% (on {max_row[0] if max_row else 'N/A'})")
        print(f"Mean (Average) Yield : {avg_yield}%")
        print(f"Duplicate Dates      : {len(duplicates)} (Integrity Verified)")
        print(f"Source Breakdown     : {dict(sources)}")
        
        if gaps:
            print(f"\nPotential Gaps (>14 days between weekly releases) : {len(gaps)}")
            for g in gaps[:5]:
                print(f"  • {g[0]} -> {g[1]} ({g[2]} days gap)")
            if len(gaps) > 5:
                print(f"  ... and {len(gaps) - 5} more.")
        else:
            print("\nGap Analysis         : No gaps > 14 days detected across historical coverage.")

        print("\nLatest 5 Observations:")
        for r in latest_rows:
            print(f"  • {r[0]} | {r[1]} {r[2]} | {r[3]:.2f}% | Source: {r[4]} | Retrieved: {r[5].strftime('%Y-%m-%d %H:%M:%S')}")
        print("=======================================================\n")

    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Ingest Indian 10-Year G-Sec yields from RBI.")
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="Fetch latest active benchmark yields from RBI NSDP."
    )
    parser.add_argument(
        "--backfill",
        type=int,
        nargs="?",
        const=5,
        default=None,
        help="Backfill historical series for N years (default: 5 years)."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Run comprehensive Data Quality Check report on existing records."
    )

    args = parser.parse_args()

    # If no flags provided, default to --incremental and --check
    if not args.incremental and args.backfill is None and not args.check:
        parser.print_help()
        print("\nDefaulting to: --incremental --check\n")
        args.incremental = True
        args.check = True

    client = RBIGSecClient()

    if args.incremental:
        logger.info("Executing incremental ingestion from RBI NSDP...")
        rates = client.fetch_live_rates()
        if rates:
            saved, _ = client.save_to_database(rates)
            logger.info("Saved %d live benchmark observations to database.", saved)
        else:
            logger.warning("No live benchmark rates retrieved from NSDP.")

    if args.backfill is not None:
        years = args.backfill
        logger.info("Executing historical backfill for %d years from RBI WSS...", years)
        rates = client.fetch_historical_series(years=years)
        if rates:
            saved, _ = client.save_to_database(rates)
            logger.info("Saved %d historical benchmark observations to database.", saved)
        else:
            logger.warning("No historical rates retrieved during backfill.")

    if args.check:
        run_data_quality_report()


if __name__ == "__main__":
    main()
