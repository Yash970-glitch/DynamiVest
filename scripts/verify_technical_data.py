"""
Technical Price Data Verification Script

Prints clean, human-readable OHLCV market price history stored in PostgreSQL
for a given company symbol.

Usage:
    .venv/bin/python -m scripts.verify_technical_data [SYMBOL]
    (defaults to RELIANCE if no symbol is provided)
"""

import sys
from backend.database.connection import get_connection


def format_currency(val) -> str:
    """Format prices in Rupees."""
    if val is None:
        return "N/A"
    return f"₹{float(val):,.2f}"


def format_volume(val) -> str:
    """Format trading volume."""
    if val is None:
        return "N/A"
    return f"{int(val):,}"


def verify_symbol(symbol: str = "RELIANCE"):

    symbol = symbol.upper().strip()
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            "SELECT company_id, company_name FROM companies WHERE symbol = %s;",
            (symbol,),
        )
        company_row = cursor.fetchone()

        if not company_row:
            print(f"❌ Company symbol '{symbol}' not found in companies table.")
            return

        company_id, company_name = company_row

        cursor.execute(
            """
            SELECT COUNT(*), MIN(candle_datetime), MAX(candle_datetime)
            FROM price_history
            WHERE company_id = %s;
            """,
            (company_id,),
        )
        total_cnt, min_dt, max_dt = cursor.fetchone()

        print("=" * 70)
        print(f"{symbol} — TECHNICAL PRICE HISTORY VERIFICATION ({company_name})")
        print("=" * 70)
        print(f"Total Daily Candles : {total_cnt:,}")
        print(f"Date Range          : {min_dt.strftime('%Y-%m-%d') if min_dt else 'N/A'} to {max_dt.strftime('%Y-%m-%d') if max_dt else 'N/A'}")
        print("-" * 70)

        cursor.execute(
            """
            SELECT candle_datetime, open_price, high_price, low_price, close_price, volume
            FROM price_history
            WHERE company_id = %s
            ORDER BY candle_datetime DESC
            LIMIT 5;
            """,
            (company_id,),
        )
        recent_rows = cursor.fetchall()

        if not recent_rows:
            print("No technical price records found.")
        else:
            print(f"{'DATE':<12} | {'OPEN':<10} | {'HIGH':<10} | {'LOW':<10} | {'CLOSE':<10} | {'VOLUME':<12}")
            print("-" * 70)
            for row in recent_rows:
                dt, o, h, l, c, v = row
                dt_str = dt.strftime('%Y-%m-%d') if dt else "N/A"
                print(f"{dt_str:<12} | {format_currency(o):<10} | {format_currency(h):<10} | {format_currency(l):<10} | {format_currency(c):<10} | {format_volume(v):<12}")

        print()

    finally:
        cursor.close()
        connection.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "RELIANCE"
    verify_symbol(symbol)


if __name__ == "__main__":
    main()
