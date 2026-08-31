"""
Financial Data Verification Script

Prints clean, human-readable financial statement data (both Quarterly and Annual)
stored in PostgreSQL for a given company symbol.

Usage:
    .venv/bin/python -m scripts.verify_financial_data [SYMBOL]
    (defaults to TCS if no symbol is provided)
"""

import sys
from decimal import Decimal
from backend.database.connection import get_connection


def format_currency(val: float | Decimal | None) -> str:
    """Format numeric values into human-readable Billions (₹X.XX B)."""
    if val is None:
        return "N/A"

    num = float(val)
    if num == 0:
        return "₹0.00"

    in_billions = num / 1_000_000_000
    if in_billions < 0:
        return f"-₹{abs(in_billions):,.2f} B"
    else:
        return f"₹{in_billions:,.2f} B"


def format_per_share(val: float | Decimal | None) -> str:
    """Format per-share values like EPS."""
    if val is None:
        return "N/A"
    return f"₹{float(val):,.2f}"


def verify_symbol(symbol: str = "TCS"):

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

        print("=" * 70)
        print(f"{symbol} — FINANCIAL DATA VERIFICATION ({company_name})")
        print("=" * 70)

        # --------------------------------------------------
        # 1. QUARTERLY RESULTS (Recent Quarters)
        # --------------------------------------------------
        print("\nQUARTERLY P&L RESULTS")
        print("-" * 70)

        cursor.execute(
            """
            SELECT period_label, period_start, period_end, revenue_from_operations,
                   total_income, total_expenses, profit_before_tax, tax_expense, eps
            FROM income_statement
            WHERE company_id = %s AND period_type = 'quarterly'
            ORDER BY period_end DESC
            LIMIT 6;
            """,
            (company_id,),
        )
        quarterly_rows = cursor.fetchall()

        if not quarterly_rows:
            print("No Quarterly P&L records found. Run quarterly loader script.")
        else:
            for row in quarterly_rows:
                label, p_start, p_end, revenue, total_inc, total_exp, pbt, tax_exp, eps = row
                print(f"{label} ({p_start} to {p_end})")
                print(f"Revenue             : {format_currency(revenue)}")
                print(f"Total Income        : {format_currency(total_inc)}")
                print(f"Total Expenses      : {format_currency(total_exp)}")
                print(f"Profit Before Tax   : {format_currency(pbt)}")
                print(f"Tax Expense         : {format_currency(tax_exp)}")
                print(f"EPS                 : {format_per_share(eps)}")
                print()

        # --------------------------------------------------
        # 2. ANNUAL INCOME STATEMENT
        # --------------------------------------------------
        print("ANNUAL INCOME STATEMENT")
        print("-" * 70)

        cursor.execute(
            """
            SELECT period_label, period_end, revenue_from_operations, total_income,
                   total_expenses, profit_before_tax, tax_expense, eps
            FROM income_statement
            WHERE company_id = %s AND period_type = 'annual'
            ORDER BY period_end DESC
            LIMIT 3;
            """,
            (company_id,),
        )
        annual_rows = cursor.fetchall()

        if not annual_rows:
            print("No Annual Income Statement records found.")
        else:
            for row in annual_rows:
                label, period_end, revenue, total_inc, total_exp, pbt, tax_exp, eps = row
                print(f"{label or ('FY ' + str(period_end.year))}")
                print(f"Revenue             : {format_currency(revenue)}")
                print(f"Total Income        : {format_currency(total_inc)}")
                print(f"Total Expenses      : {format_currency(total_exp)}")
                print(f"Profit Before Tax   : {format_currency(pbt)}")
                print(f"Tax Expense         : {format_currency(tax_exp)}")
                print(f"EPS                 : {format_per_share(eps)}")
                print()

        # --------------------------------------------------
        # 3. ANNUAL BALANCE SHEET
        # --------------------------------------------------
        print("ANNUAL BALANCE SHEET")
        print("-" * 70)

        cursor.execute(
            """
            SELECT period_label, period_end, total_assets, current_assets,
                   total_liabilities, total_equity, cash_and_cash_equivalents
            FROM balance_sheet
            WHERE company_id = %s AND period_type = 'annual'
            ORDER BY period_end DESC
            LIMIT 3;
            """,
            (company_id,),
        )
        bs_rows = cursor.fetchall()

        if not bs_rows:
            print("No Balance Sheet records found.")
        else:
            for row in bs_rows:
                label, period_end, total_assets, current_assets, total_liab, total_equity, cash = row
                print(f"{label or ('FY ' + str(period_end.year))}")
                print(f"Total Assets        : {format_currency(total_assets)}")
                print(f"Current Assets      : {format_currency(current_assets)}")
                print(f"Total Liabilities   : {format_currency(total_liab)}")
                print(f"Total Equity        : {format_currency(total_equity)}")
                print(f"Cash                : {format_currency(cash)}")
                print()

        # --------------------------------------------------
        # 4. ANNUAL CASH FLOW STATEMENT
        # --------------------------------------------------
        print("ANNUAL CASH FLOW")
        print("-" * 70)

        cursor.execute(
            """
            SELECT period_label, period_end, cash_flows_from_operating_activities,
                   cash_flows_from_investing_activities,
                   cash_flows_from_financing_activities, net_cash_flow
            FROM cash_flow_statement
            WHERE company_id = %s AND period_type = 'annual'
            ORDER BY period_end DESC
            LIMIT 3;
            """,
            (company_id,),
        )
        cf_rows = cursor.fetchall()

        if not cf_rows:
            print("No Cash Flow Statement records found.")
        else:
            for row in cf_rows:
                label, period_end, ocf, icf, fcf, net_cf = row
                print(f"{label or ('FY ' + str(period_end.year))}")
                print(f"Operating CF        : {format_currency(ocf)}")
                print(f"Investing CF        : {format_currency(icf)}")
                print(f"Financing CF        : {format_currency(fcf)}")
                print(f"Net Cash Flow       : {format_currency(net_cf)}")
                print()

    finally:
        cursor.close()
        connection.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "TCS"
    verify_symbol(symbol)


if __name__ == "__main__":
    main()
