"""
Market Index Data Quality Auditor

Audits all index price series stored in PostgreSQL (index_price_history & market_indexes):
- Row counts and historical span (earliest to latest candle)
- Null, zero, or negative price occurrences
- Duplicate timestamps
- OHLC Invariants (High >= Open/Close/Low, Low <= Open/Close)
- Volume anomalies & suspicious abnormal daily returns
- Stale/non-moving price series
- Quality status (PASS / WARNING / FAIL)
"""

import sys
from pathlib import Path
from typing import Dict, Any, List
import pandas as pd
import numpy as np

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.database.connection import get_connection
from backend.providers.yahoo.index import YahooIndexAPI


class MarketIndexAuditor:

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self._connection = connection

    @property
    def connection(self):
        if self._connection is None:
            self._connection = get_connection()
        return self._connection

    def audit_all_indices(self) -> List[Dict[str, Any]]:
        cursor = self.connection.cursor()
        try:
            # 1. Fetch all indexes in market_indexes
            cursor.execute(
                """
                SELECT 
                    m.index_id, m.index_symbol, m.index_name, m.index_type, m.index_sub_type,
                    dp.provider_name
                FROM market_indexes m
                LEFT JOIN data_providers dp ON m.provider_id = dp.provider_id
                ORDER BY m.index_id ASC;
                """
            )
            indexes = cursor.fetchall()
            if not indexes:
                print("⚠️ No indexes found in market_indexes table.")
                return []

            yahoo_api = YahooIndexAPI()
            audit_results = []

            for idx_id, sym, name, idx_type, sub_type, provider in indexes:
                yahoo_ticker = yahoo_api.get_yahoo_ticker(sym)

                # Fetch all candles for this index
                cursor.execute(
                    """
                    SELECT 
                        candle_datetime, timeframe, open_price, high_price, low_price, close_price, volume
                    FROM index_price_history
                    WHERE index_id = %s
                    ORDER BY candle_datetime ASC;
                    """,
                    (idx_id,),
                )
                cols = [desc[0] for desc in cursor.description]
                rows = cursor.fetchall()

                if not rows:
                    audit_results.append({
                        "index_id": idx_id,
                        "index_symbol": sym,
                        "index_name": name,
                        "index_type": idx_type or "INDEX",
                        "yahoo_ticker": yahoo_ticker or "N/A",
                        "row_count": 0,
                        "earliest_date": None,
                        "latest_date": None,
                        "duplicate_count": 0,
                        "null_count": 0,
                        "invalid_ohlc_count": 0,
                        "zero_negative_price_count": 0,
                        "suspicious_jump_count": 0,
                        "stale_series_count": 0,
                        "status": "FAIL",
                        "warnings": ["No historical candles found in index_price_history."],
                    })
                    continue

                df = pd.DataFrame(rows, columns=cols)
                df["candle_datetime"] = pd.to_datetime(df["candle_datetime"])
                
                # Convert price columns to float
                for p_col in ["open_price", "high_price", "low_price", "close_price"]:
                    df[p_col] = df[p_col].astype(float)

                row_count = len(df)
                earliest_date = df["candle_datetime"].min().strftime("%Y-%m-%d")
                latest_date = df["candle_datetime"].max().strftime("%Y-%m-%d")

                # Check 1: Duplicate timestamps
                dup_count = int(df.duplicated(subset=["candle_datetime"]).sum())

                # Check 2: Nulls in OHLC
                null_count = int(df[["open_price", "high_price", "low_price", "close_price"]].isna().sum().sum())

                # Check 3: Zero or negative prices
                zero_neg_count = int(
                    ((df["open_price"] <= 0) | (df["high_price"] <= 0) | (df["low_price"] <= 0) | (df["close_price"] <= 0)).sum()
                )

                # Check 4: OHLC Invariant Violations
                # High >= Open, High >= Close, High >= Low, Low <= Open, Low <= Close
                invalid_ohlc = (
                    (df["high_price"] < df["open_price"] - 1e-4) |
                    (df["high_price"] < df["close_price"] - 1e-4) |
                    (df["high_price"] < df["low_price"] - 1e-4) |
                    (df["low_price"] > df["open_price"] + 1e-4) |
                    (df["low_price"] > df["close_price"] + 1e-4)
                )
                invalid_ohlc_count = int(invalid_ohlc.sum())

                # Check 5: Suspicious price jumps (> 25% single day for broad indices; India VIX exempt from 25% threshold)
                df["daily_return"] = df["close_price"].pct_change()
                threshold = 0.50 if "VIX" in sym.upper() else 0.25
                suspicious_jumps = int((df["daily_return"].abs() > threshold).sum())

                # Check 6: Stale series (same close price for >= 5 consecutive sessions)
                same_price = (df["close_price"] == df["close_price"].shift(1))
                # Longest consecutive stretch of same price
                same_price_blocks = (~same_price).cumsum()
                max_consecutive_flat = int(df.groupby(same_price_blocks)["close_price"].count().max()) if not df.empty else 0

                warnings = []
                status = "PASS"

                if dup_count > 0:
                    warnings.append(f"{dup_count} duplicate timestamps found.")
                    status = "WARNING"
                if null_count > 0:
                    warnings.append(f"{null_count} null OHLC values found.")
                    status = "FAIL"
                if zero_neg_count > 0:
                    warnings.append(f"{zero_neg_count} zero or negative prices detected.")
                    status = "FAIL"
                if invalid_ohlc_count > 0:
                    warnings.append(f"{invalid_ohlc_count} invalid OHLC invariant violations (e.g. High < Low).")
                    status = "WARNING"
                if suspicious_jumps > 0 and "VIX" not in sym.upper():
                    warnings.append(f"{suspicious_jumps} abnormal single-day return jumps (> 25%).")
                    status = "WARNING"
                if max_consecutive_flat >= 7:
                    warnings.append(f"Stale series detected: identical prices for {max_consecutive_flat} consecutive sessions.")
                    status = "WARNING"
                if row_count < 200:
                    warnings.append(f"Short historical span: only {row_count} candles.")
                    status = "WARNING"

                audit_results.append({
                    "index_id": idx_id,
                    "index_symbol": sym,
                    "index_name": name,
                    "index_type": idx_type or "INDEX",
                    "yahoo_ticker": yahoo_ticker or "N/A",
                    "row_count": row_count,
                    "earliest_date": earliest_date,
                    "latest_date": latest_date,
                    "duplicate_count": dup_count,
                    "null_count": null_count,
                    "invalid_ohlc_count": invalid_ohlc_count,
                    "zero_negative_price_count": zero_neg_count,
                    "suspicious_jump_count": suspicious_jumps,
                    "max_consecutive_flat": max_consecutive_flat,
                    "status": status,
                    "warnings": warnings,
                })

            return audit_results

        finally:
            cursor.close()

    def close(self):
        if not self._external_conn and self._connection:
            self._connection.close()


def print_audit_report(results: List[Dict[str, Any]]):
    print("=" * 115)
    print("DYNAMIVEST MARKET INDEX & MACRO ASSET DATA QUALITY AUDIT REPORT")
    print("=" * 115)

    header = f"{'Symbol':<12} | {'Name':<24} | {'Yahoo Ticker':<18} | {'Rows':<5} | {'Date Range':<23} | {'Status'}"
    print(header)
    print("-" * 115)

    pass_count = 0
    warning_count = 0
    fail_count = 0

    for r in results:
        sym = r["index_symbol"]
        name = r["index_name"][:24]
        ticker = r["yahoo_ticker"][:18]
        rows = r["row_count"]
        d_range = f"{r['earliest_date']} to {r['latest_date']}" if r["earliest_date"] else "No Data"
        st = r["status"]

        if st == "PASS":
            pass_count += 1
            st_colored = "[ PASS ]"
        elif st == "WARNING":
            warning_count += 1
            st_colored = "[ WARNING ]"
        else:
            fail_count += 1
            st_colored = "[ FAIL ]"

        print(f"{sym:<12} | {name:<24} | {ticker:<18} | {rows:<5} | {d_range:<23} | {st_colored}")

    print("-" * 115)
    print(f"Total Instruments Audited : {len(results)}")
    print(f"  ✓ PASS    : {pass_count}")
    print(f"  ⚠ WARNING : {warning_count}")
    print(f"  ✗ FAIL    : {fail_count}")
    print("=" * 115)

    # Detailed warnings breakdown
    warnings_found = [r for r in results if r["warnings"]]
    if warnings_found:
        print("\nDETAILED OBSERVATIONS & WARNINGS:")
        print("-" * 115)
        for r in warnings_found:
            print(f"• {r['index_symbol']} ({r['index_name']}):")
            for w in r["warnings"]:
                print(f"    - {w}")
    else:
        print("\n✓ All price series passed data integrity checks with zero anomalies.")


def main():
    auditor = MarketIndexAuditor()
    try:
        results = auditor.audit_all_indices()
        print_audit_report(results)
    finally:
        auditor.close()


if __name__ == "__main__":
    main()
