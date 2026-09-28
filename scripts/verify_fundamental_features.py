"""
Fundamental Features Verification Inspector

Displays clean, human-readable precomputed fundamental features (Growth, Profitability,
Financial Strength, Cash Flow Quality, and Operating Efficiency) stored in the
Fundamental Feature Store for any company.

Usage:
    .venv/bin/python -m scripts.verify_fundamental_features [SYMBOL]
    (defaults to TCS if no symbol provided)
"""

import sys
from decimal import Decimal
from backend.features.fundamental.service import FundamentalFeatureService


def fmt_pct(val) -> str:
    if val is None or val == "":
        return "N/A"
    return f"{float(val) * 100:+.2f}%"


def fmt_ratio(val) -> str:
    if val is None or val == "":
        return "N/A"
    return f"{float(val):.2f}x"


def fmt_days(val) -> str:
    if val is None or val == "":
        return "N/A"
    return f"{float(val):.1f} Days"


def fmt_inr(val) -> str:
    if val is None or val == "":
        return "N/A"
    num = float(val)
    if num == 0:
        return "₹0.00"
    in_b = num / 1_000_000_000
    if in_b < 0:
        return f"-₹{abs(in_b):,.2f} B"
    return f"₹{in_b:,.2f} B"


def verify_symbol(symbol: str = "TCS"):
    symbol = symbol.strip().upper()
    service = FundamentalFeatureService()

    try:
        data = service.get_latest_fundamentals(symbol=symbol)

        if not data:
            print(f"❌ No precomputed fundamental features found for '{symbol}'.")
            print(f"   Run: .venv/bin/python -m scripts.compute_company_fundamental_features {symbol}")
            return

        print("=" * 75)
        print(f"{data['symbol']} — FUNDAMENTAL FEATURE STORE VERIFICATION ({data['company_name']})")
        print("=" * 75)

        q = data.get("latest_quarter") or {}
        a = data.get("latest_annual") or {}

        # 1. Period Headers
        q_label = f"{q.get('fiscal_year', '')} {q.get('fiscal_quarter', '')} (Ended {q.get('period_end_date')})" if q else "N/A"
        a_label = f"FY {a.get('fiscal_year', '')} (Ended {a.get('period_end_date')})" if a else "N/A"

        print(f"Latest Quarter      : {q_label}")
        print(f"Latest Full Year    : {a_label}")
        print("-" * 75)

        # ----------------------------------------------------
        # A. Growth Features
        # ----------------------------------------------------
        print("\n1. GROWTH METRICS")
        print("-" * 75)
        print(f"{'Metric':<25} | {'Quarter QoQ':<14} | {'Quarter YoY':<14} | {'Quarter TTM':<14} | {'Annual YoY'}")
        print("-" * 75)

        metrics = [
            ("Revenue Growth", "revenue_qoq_growth", "revenue_yoy_growth", "revenue_ttm_growth", "revenue_yoy_growth"),
            ("EBITDA Growth", "ebitda_qoq_growth", "ebitda_yoy_growth", "ebitda_ttm_growth", "ebitda_yoy_growth"),
            ("EBIT Growth", "ebit_qoq_growth", "ebit_yoy_growth", "ebit_ttm_growth", "ebit_yoy_growth"),
            ("PAT (Net Profit) Growth", "pat_qoq_growth", "pat_yoy_growth", "pat_ttm_growth", "pat_yoy_growth"),
            ("EPS Growth", "eps_qoq_growth", "eps_yoy_growth", "eps_ttm_growth", "eps_yoy_growth"),
        ]

        for title, k_qoq, k_qyoy, k_ttm, k_ayoy in metrics:
            val_qoq = fmt_pct(q.get(k_qoq))
            val_qyoy = fmt_pct(q.get(k_qyoy))
            val_ttm = fmt_pct(q.get(k_ttm))
            val_ayoy = fmt_pct(a.get(k_ayoy))
            print(f"{title:<25} | {val_qoq:<14} | {val_qyoy:<14} | {val_ttm:<14} | {val_ayoy}")

        # ----------------------------------------------------
        # B. Profitability Features
        # ----------------------------------------------------
        print("\n2. PROFITABILITY & MARGINS")
        print("-" * 75)
        print(f"Gross Margin (Latest Qtr / FY)   : {fmt_pct(q.get('gross_margin'))} / {fmt_pct(a.get('gross_margin'))}")
        print(f"EBITDA Margin (Latest Qtr / FY)  : {fmt_pct(q.get('ebitda_margin'))} / {fmt_pct(a.get('ebitda_margin'))}")
        print(f"EBIT Margin (Latest Qtr / FY)    : {fmt_pct(q.get('ebit_margin'))} / {fmt_pct(a.get('ebit_margin'))}")
        print(f"PAT Margin (Latest Qtr / FY)     : {fmt_pct(q.get('pat_margin'))} / {fmt_pct(a.get('pat_margin'))}")
        print(f"Return on Equity (ROE - Annual)  : {fmt_pct(a.get('roe'))}")
        print(f"Return on Cap Employed (ROCE)    : {fmt_pct(a.get('roce'))}")
        print(f"Return on Assets (ROA - Annual)  : {fmt_pct(a.get('roa'))}")

        # ----------------------------------------------------
        # C. Financial Strength & Solvency
        # ----------------------------------------------------
        print("\n3. FINANCIAL STRENGTH & SOLVENCY")
        print("-" * 75)
        print(f"Debt to Equity Ratio             : {fmt_ratio(a.get('debt_to_equity'))}")
        print(f"Net Debt to EBITDA               : {fmt_ratio(a.get('net_debt_to_ebitda'))}")
        print(f"Interest Coverage Ratio          : {fmt_ratio(a.get('interest_coverage'))}")
        print(f"Current Ratio (Liquidity)        : {fmt_ratio(a.get('current_ratio'))}")
        print(f"Cash to Debt Ratio               : {fmt_ratio(a.get('cash_to_debt'))}")

        # ----------------------------------------------------
        # D. Cash Flow Quality
        # ----------------------------------------------------
        print("\n4. CASH FLOW QUALITY")
        print("-" * 75)
        print(f"Free Cash Flow (FCF - Annual)    : {fmt_inr(a.get('fcf'))}")
        print(f"CFO / PAT (Cash Conversion)      : {fmt_ratio(a.get('cfo_to_pat'))}")
        print(f"FCF / PAT (Free Cash Conversion) : {fmt_ratio(a.get('fcf_to_pat'))}")
        print(f"CFO Margin (% of Revenue)        : {fmt_pct(a.get('cfo_margin'))}")
        print(f"CFO YoY Growth                   : {fmt_pct(a.get('cfo_yoy_growth'))}")
        print(f"FCF YoY Growth                   : {fmt_pct(a.get('fcf_yoy_growth'))}")

        # ----------------------------------------------------
        # E. Operating Efficiency
        # ----------------------------------------------------
        print("\n5. OPERATING EFFICIENCY & WORKING CAPITAL")
        print("-" * 75)
        print(f"Asset Turnover Ratio             : {fmt_ratio(a.get('asset_turnover'))}")
        print(f"Receivable Days (DSO)            : {fmt_days(a.get('receivable_days'))}")
        print(f"Inventory Days (DIO)             : {fmt_days(a.get('inventory_days'))}")
        print(f"Payable Days (DPO)               : {fmt_days(a.get('payable_days'))}")

        print()
        print("=" * 75)
        print("✓ Fundamental feature store verification complete.")
        print("=" * 75)

    finally:
        service.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "TCS"
    verify_symbol(symbol)


if __name__ == "__main__":
    main()
