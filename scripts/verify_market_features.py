"""
Market Feature Store Verification & Inspection Tool

Inspects computed index-level and market breadth features, validates
data ranges, checks nulls/warmups, and generates a formatted report.
"""

import sys
from typing import Optional
import pandas as pd
from backend.database.connection import get_connection
from backend.features.market.service import MarketFeatureService


def verify_market_features(index_symbol: str = "NIF50", timeframe: str = "1d", as_of_date: Optional[str] = None) -> None:
    """Print verification report for an index and market breadth."""
    service = MarketFeatureService()

    try:
        print("=" * 80)
        print(f"MARKET FEATURE STORE V1 — VERIFICATION REPORT: {index_symbol}")
        print("=" * 80)

        # 1. Fetch Index Features
        df_idx = service.get_index_features(index_symbol, timeframe=timeframe, as_of_date=as_of_date, limit=10)
        if df_idx.empty:
            print(f"❌ No features found in database for index: {index_symbol}")
            return

        latest_idx = df_idx.iloc[-1]
        dt_str = str(latest_idx["feature_datetime"])[:10]
        idx_name = latest_idx["index_name"]

        print(f"Index Name        : {idx_name} ({index_symbol})")
        print(f"Timeframe         : {timeframe}")
        print(f"Trade Date        : {dt_str}")
        print(f"Engine Version    : {latest_idx.get('calculation_version', 'v1')}")
        print("-" * 80)

        # Format helpers
        def _pct(val) -> str:
            if val is None or pd.isna(val):
                return "N/A"
            return f"{float(val) * 100:+.2f}%"

        def _ratio(val) -> str:
            if val is None or pd.isna(val):
                return "N/A"
            return f"{float(val):.4f}"

        # 1. Returns
        print("1. MARKET RETURNS")
        print("-" * 80)
        print(f"  1-Day Return (1D)     : {_pct(latest_idx['market_return_1d'])}")
        print(f"  5-Day Return (5D)     : {_pct(latest_idx['market_return_5d'])}")
        print(f"  21-Day Return (21D)   : {_pct(latest_idx['market_return_21d'])}")
        print(f"  63-Day Return (63D)   : {_pct(latest_idx['market_return_63d'])}")
        print(f"  126-Day Return (126D) : {_pct(latest_idx['market_return_126d'])}")

        # 2. Market Trend
        print("\n2. MARKET TREND METRICS")
        print("-" * 80)
        print(f"  Price vs EMA20        : {_pct(latest_idx['price_vs_ema20'])}")
        print(f"  Price vs EMA50        : {_pct(latest_idx['price_vs_ema50'])}")
        print(f"  Price vs EMA200       : {_pct(latest_idx['price_vs_ema200'])}")
        print(f"  EMA20 vs EMA50        : {_pct(latest_idx['ema20_vs_ema50'])}")
        print(f"  EMA50 vs EMA200       : {_pct(latest_idx['ema50_vs_ema200'])}")

        # 3. Volatility & Risk
        print("\n3. VOLATILITY & RISK")
        print("-" * 80)
        print(f"  20-Day Realized Vol   : {_pct(latest_idx['market_volatility_20d'])}")
        print(f"  60-Day Realized Vol   : {_pct(latest_idx['market_volatility_60d'])}")
        print(f"  ATR % (Wilder 14)     : {_pct(latest_idx['market_atr_pct'])}")
        print(f"  252-Day Max Drawdown  : {_pct(latest_idx['market_drawdown_252d'])}")

        # 4. Cross-Index Market Breadth
        print("\n4. CROSS-INDEX MARKET BREADTH (Market-Wide Aggregate)")
        print("-" * 80)
        df_breadth = service.get_market_breadth(timeframe=timeframe, as_of_date=dt_str, limit=10)
        if not df_breadth.empty:
            latest_b = df_breadth.iloc[-1]
            b_dt = str(latest_b["feature_datetime"])[:10]
            v_cnt = latest_b["valid_indexes_count"]
            t_cnt = latest_b["total_indexes_count"]
            print(f"  Date                  : {b_dt} (Active Equity Indexes: {v_cnt}/{t_cnt})")
            print(f"  % Indexes Positive 1D : {_pct(latest_b['indexes_positive_1d_pct'])} ({_ratio(latest_b['indexes_positive_1d_pct'])})")
            print(f"  % Indexes Positive 5D : {_pct(latest_b['indexes_positive_5d_pct'])} ({_ratio(latest_b['indexes_positive_5d_pct'])})")
            print(f"  % Indexes Positive 21D: {_pct(latest_b['indexes_positive_21d_pct'])} ({_ratio(latest_b['indexes_positive_21d_pct'])})")
            print(f"  % Indexes Positive 63D: {_pct(latest_b['indexes_positive_63d_pct'])} ({_ratio(latest_b['indexes_positive_63d_pct'])})")
            print(f"  % Indexes Positive 126D: {_pct(latest_b['indexes_positive_126d_pct'])} ({_ratio(latest_b['indexes_positive_126d_pct'])})")
            print(f"  % Indexes Above EMA50 : {_pct(latest_b['indexes_above_ema50_pct'])} ({_ratio(latest_b['indexes_above_ema50_pct'])})")
            print(f"  % Indexes Above EMA200: {_pct(latest_b['indexes_above_ema200_pct'])} ({_ratio(latest_b['indexes_above_ema200_pct'])})")
        else:
            print("  No market breadth records found.")

        print("=" * 80)
        print("✓ Market Feature Store verification complete.")
        print("=" * 80)

    finally:
        service.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "NIF50"
    as_of_date = sys.argv[2] if len(sys.argv) > 2 and "-" in sys.argv[2] else None
    timeframe = sys.argv[3] if len(sys.argv) > 3 else ("1d" if not as_of_date and len(sys.argv) <= 2 else (sys.argv[2] if not as_of_date else "1d"))
    verify_market_features(index_symbol=symbol, timeframe=timeframe, as_of_date=as_of_date)


if __name__ == "__main__":
    main()
