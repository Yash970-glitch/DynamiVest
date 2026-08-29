"""
Verify Index Price History Data in PostgreSQL

Usage:
    .venv/bin/python -m scripts.verify_index_prices [INDEX_SYMBOL]
    (defaults to NIF50 if no symbol provided)
"""

import sys
from backend.database.connection import get_connection


def format_currency(val) -> str:
    """Format index prices."""
    if val is None:
        return "N/A"
    return f"{float(val):,.2f}"


def format_volume(val) -> str:
    """Format index volume."""
    if val is None:
        return "N/A"
    return f"{int(val):,}"


def verify_index_prices(index_symbol: str = "NIF50"):

    index_symbol = index_symbol.upper().strip()
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            SELECT index_id, index_name, index_type, exchange
            FROM market_indexes
            WHERE index_symbol = %s;
            """,
            (index_symbol,),
        )
        row = cursor.fetchone()

        if not row:
            print(f"❌ Index symbol '{index_symbol}' not found in market_indexes table.")
            return

        index_id, index_name, index_type, exchange = row

        cursor.execute(
            """
            SELECT COUNT(*), MIN(candle_datetime), MAX(candle_datetime)
            FROM index_price_history
            WHERE index_id = %s;
            """,
            (index_id,),
        )
        total_cnt, min_dt, max_dt = cursor.fetchone()

        print("=" * 70)
        print(f"{index_symbol} — INDEX PRICE HISTORY VERIFICATION ({index_name})")
        print("=" * 70)
        print(f"Total Daily Candles : {total_cnt:,}")
        print(f"Date Range          : {min_dt.strftime('%Y-%m-%d') if min_dt else 'N/A'} to {max_dt.strftime('%Y-%m-%d') if max_dt else 'N/A'}")
        print("-" * 70)

        cursor.execute(
            """
            SELECT candle_datetime, open_price, high_price, low_price, close_price, volume, change_pct
            FROM index_price_history
            WHERE index_id = %s
            ORDER BY candle_datetime DESC
            LIMIT 5;
            """,
            (index_id,),
        )
        recent_rows = cursor.fetchall()

        if not recent_rows:
            print("No index price records found.")
        else:
            print(f"{'DATE':<12} | {'OPEN':<10} | {'HIGH':<10} | {'LOW':<10} | {'CLOSE':<10} | {'CHANGE %':<10} | {'VOLUME':<12}")
            print("-" * 70)
            for row in recent_rows:
                dt, o, h, l, c, v, pct = row
                dt_str = dt.strftime('%Y-%m-%d') if dt else "N/A"
                pct_str = f"{float(pct):+.2f}%" if pct is not None else "N/A"
                print(f"{dt_str:<12} | {format_currency(o):<10} | {format_currency(h):<10} | {format_currency(l):<10} | {format_currency(c):<10} | {pct_str:<10} | {format_volume(v):<12}")

        print()

    finally:
        cursor.close()
        connection.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "NIF50"
    verify_index_prices(symbol)


if __name__ == "__main__":
    main()
