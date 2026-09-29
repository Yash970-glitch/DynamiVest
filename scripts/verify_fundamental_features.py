"""
Fundamental Features Verification Inspector

Displays clean, human-readable precomputed fundamental features across all 7 groups:
Growth, Profitability, Liquidity, Solvency & Leverage, Operating Efficiency,
Cash Flow Quality, and Valuation Multiples.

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

        print("=" * 80)
        print(f"{data['symbol']} — FUNDAMENTAL FEATURE STORE VERIFICATION ({data['company_name']})")
        print("=" * 80)

        q = data.get("quarterly") or {}
        a = data.get("annual") or {}

        # 1. Period Headers
        q_label = f"{q.get('fiscal_year', '')} {q.get('fiscal_quarter', '')} (Ended {q.get('period_end_date')})" if q else "N/A"
        a_label = f"FY {a.get('fiscal_year', '')} (Ended {a.get('period_end_date')})" if a else "N/A"

        print(f"Latest Quarter      : {q_label}")
        print(f"Latest Full Year    : {a_label}")
        print("-" * 80)

        # ----------------------------------------------------
        # A. Growth Features (15)
        # ----------------------------------------------------
        print("\n1. GROWTH METRICS")
        print("-" * 80)
        print(f"{'Metric':<25} | {'Quarter QoQ':<14} | {'Quarter YoY':<14} | {'Quarter TTM':<14} | {'Annual YoY'}")
        print("-" * 80)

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
        # B. Profitability Features (8)
        # ----------------------------------------------------
        print("\n2. PROFITABILITY & RETURN METRICS")
        print("-" * 80)
        print(f"Gross Margin (Latest Qtr / FY)   : {fmt_pct(q.get('gross_margin'))} / {fmt_pct(a.get('gross_margin'))}")
        print(f"EBITDA Margin (Latest Qtr / FY)  : {fmt_pct(q.get('ebitda_margin'))} / {fmt_pct(a.get('ebitda_margin'))}")
        print(f"EBIT Margin (Latest Qtr / FY)    : {fmt_pct(q.get('ebit_margin'))} / {fmt_pct(a.get('ebit_margin'))}")
        print(f"PAT Margin (Latest Qtr / FY)     : {fmt_pct(q.get('pat_margin'))} / {fmt_pct(a.get('pat_margin'))}")
        print(f"Return on Equity (ROE - Annual)  : {fmt_pct(a.get('roe'))}")
        print(f"Return on Cap Employed (ROCE)    : {fmt_pct(a.get('roce'))}")
        print(f"Return on Assets (ROA - Annual)  : {fmt_pct(a.get('roa'))}")
        print(f"Return on Invested Capital (ROIC): {fmt_pct(a.get('roic'))}")

        # ----------------------------------------------------
        # C. Liquidity & Solvency Features (8)
        # ----------------------------------------------------
        print("\n3. LIQUIDITY, SOLVENCY & LEVERAGE")
        print("-" * 80)
        print(f"Current Ratio (Liquidity)        : {fmt_ratio(a.get('current_ratio'))}")
        print(f"Quick Ratio (Acid-Test)          : {fmt_ratio(a.get('quick_ratio'))}")
        print(f"Cash Ratio (Cash / CL)           : {fmt_ratio(a.get('cash_ratio'))}")
        print(f"Debt to Equity Ratio             : {fmt_ratio(a.get('debt_to_equity'))}")
        print(f"Debt to Total Assets             : {fmt_ratio(a.get('debt_to_assets'))}")
        print(f"Net Debt to EBITDA               : {fmt_ratio(a.get('net_debt_to_ebitda'))}")
        print(f"Interest Coverage Ratio          : {fmt_ratio(a.get('interest_coverage'))}")
        print(f"Cash to Debt Ratio               : {fmt_ratio(a.get('cash_to_debt'))}")

        # ----------------------------------------------------
        # D. Cash Flow Quality (7)
        # ----------------------------------------------------
        print("\n4. CASH FLOW QUALITY")
        print("-" * 80)
        print(f"Free Cash Flow (FCF - Annual)    : {fmt_inr(a.get('fcf'))}")
        print(f"CFO / PAT (Cash Conversion)      : {fmt_ratio(a.get('cfo_to_pat'))}")
        print(f"FCF / PAT (Free Cash Conversion) : {fmt_ratio(a.get('fcf_to_pat'))}")
        print(f"CFO Margin (% of Revenue)        : {fmt_pct(a.get('cfo_margin'))}")
        print(f"FCF Margin (% of Revenue)        : {fmt_pct(a.get('fcf_margin'))}")
        print(f"CFO YoY Growth                   : {fmt_pct(a.get('cfo_yoy_growth'))}")
        print(f"FCF YoY Growth                   : {fmt_pct(a.get('fcf_yoy_growth'))}")

        # ----------------------------------------------------
        # E. Operating Efficiency (5)
        # ----------------------------------------------------
        print("\n5. OPERATING EFFICIENCY & WORKING CAPITAL")
        print("-" * 80)
        print(f"Asset Turnover Ratio             : {fmt_ratio(a.get('asset_turnover'))}")
        print(f"Receivable Days (DSO)            : {fmt_days(a.get('receivable_days'))}")
        print(f"Inventory Days (DIO)             : {fmt_days(a.get('inventory_days'))}")
        print(f"Payable Days (DPO)               : {fmt_days(a.get('payable_days'))}")
        print(f"Cash Conversion Cycle (CCC)      : {fmt_days(a.get('cash_conversion_cycle'))}")

        # ----------------------------------------------------
        # F. Valuation Multiples (11)
        # ----------------------------------------------------
        print("\n6. VALUATION & MARKET-BASED MULTIPLES (Point-in-Time)")
        print("-" * 80)
        print(f"P/E Ratio (Price / EPS)          : {fmt_ratio(a.get('pe_ratio'))}")
        print(f"P/B Ratio (Price / Book Value)   : {fmt_ratio(a.get('pb_ratio'))}")
        print(f"P/S Ratio (Price / Sales)        : {fmt_ratio(a.get('ps_ratio'))}")
        print(f"EV / EBITDA                      : {fmt_ratio(a.get('ev_to_ebitda'))}")
        print(f"EV / EBIT                        : {fmt_ratio(a.get('ev_to_ebit'))}")
        print(f"EV / Sales                       : {fmt_ratio(a.get('ev_to_sales'))}")
        print(f"Earnings Yield (1 / PE)          : {fmt_pct(a.get('earnings_yield'))}")
        print(f"Free Cash Flow Yield (FCF/Mcap)  : {fmt_pct(a.get('fcf_yield'))}")
        print(f"Dividend Yield (Div / Mcap)      : {fmt_pct(a.get('dividend_yield'))}")
        print(f"Dividend Payout Ratio (Div / PAT): {fmt_pct(a.get('dividend_payout_ratio'))}")
        print(f"PEG Ratio (PE / Growth)          : {fmt_ratio(a.get('peg_ratio'))}")

        print()
        print("=" * 80)
        print("✓ Fundamental feature store verification complete.")
        print("=" * 80)

    finally:
        service.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "TCS"
    verify_symbol(symbol)


if __name__ == "__main__":
    main()
