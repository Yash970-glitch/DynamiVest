"""
Verify Index Constituents Data in PostgreSQL

Usage:
    .venv/bin/python -m scripts.verify_index_constituents [INDEX_SYMBOL]
    (defaults to NIF50 if no symbol provided)
"""

import sys
from backend.database.connection import get_connection


def verify_index_constituents(index_symbol: str = "NIF50"):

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
            SELECT ic.index_constituent_id, c.symbol, c.company_name, c.sector_id, ic.effective_from
            FROM index_constituents ic
            JOIN companies c ON ic.company_id = c.company_id
            WHERE ic.index_id = %s
            ORDER BY c.symbol;
            """,
            (index_id,),
        )
        constituents = cursor.fetchall()

        print("=" * 70)
        print(f"{index_symbol} — INDEX CONSTITUENTS VERIFICATION ({index_name})")
        print("=" * 70)
        print(f"Type              : {index_type}")
        print(f"Exchange          : {exchange}")
        print(f"Total Constituents: {len(constituents)}")
        print("-" * 70)

        if not constituents:
            print("No constituents found for this index.")
        else:
            print(f"{'SYMBOL':<15} | {'COMPANY NAME':<40} | {'EFFECTIVE FROM'}")
            print("-" * 70)
            for c_id, sym, name, sec_id, eff_date in constituents[:15]:
                print(f"{sym:<15} | {name[:40]:<40} | {eff_date}")
            if len(constituents) > 15:
                print(f"... and {len(constituents) - 15} more constituents.")

        print()

    finally:
        cursor.close()
        connection.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "NIF50"
    verify_index_constituents(symbol)


if __name__ == "__main__":
    main()
