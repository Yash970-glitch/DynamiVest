"""
Fundamental Feature Registry

Defines official metadata, formula specifications, lookback requirements,
and versioning for the 54 approved Fundamental Features across 7 groups:
Growth, Profitability, Liquidity, Solvency & Leverage, Operating Efficiency,
Cash Flow Quality, and Valuation / Market-Based Ratios.
"""

from typing import Any, Dict, List


FUNDAMENTAL_FEATURE_REGISTRY: Dict[str, Dict[str, Any]] = {
    # ====================================================
    # A. GROWTH FEATURES (15)
    # ====================================================
    "revenue_qoq_growth": {
        "category": "growth",
        "description": "Quarter-over-Quarter Revenue Growth",
        "formula": "(Revenue_t / Revenue_{t-1}) - 1",
        "period_type": "quarterly",
        "version": "v1",
    },
    "revenue_yoy_growth": {
        "category": "growth",
        "description": "Year-over-Year Revenue Growth (Qtr vs Same Qtr Prior Year or FY vs Prior FY)",
        "formula": "(Revenue_t / Revenue_{t-4}) - 1 [Qtr] or (Revenue_FY / Revenue_{FY-1}) - 1 [Annual]",
        "period_type": "both",
        "version": "v1",
    },
    "revenue_ttm_growth": {
        "category": "growth",
        "description": "Trailing 12-Month Revenue Growth",
        "formula": "(Revenue_TTM_t / Revenue_TTM_{t-4}) - 1",
        "period_type": "quarterly",
        "version": "v1",
    },
    "ebitda_qoq_growth": {
        "category": "growth",
        "description": "Quarter-over-Quarter EBITDA Growth",
        "formula": "(EBITDA_t / EBITDA_{t-1}) - 1",
        "period_type": "quarterly",
        "version": "v1",
    },
    "ebitda_yoy_growth": {
        "category": "growth",
        "description": "Year-over-Year EBITDA Growth",
        "formula": "(EBITDA_t / EBITDA_{t-4}) - 1 [Qtr] or (EBITDA_FY / EBITDA_{FY-1}) - 1 [Annual]",
        "period_type": "both",
        "version": "v1",
    },
    "ebitda_ttm_growth": {
        "category": "growth",
        "description": "Trailing 12-Month EBITDA Growth",
        "formula": "(EBITDA_TTM_t / EBITDA_TTM_{t-4}) - 1",
        "period_type": "quarterly",
        "version": "v1",
    },
    "ebit_qoq_growth": {
        "category": "growth",
        "description": "Quarter-over-Quarter EBIT Growth",
        "formula": "(EBIT_t / EBIT_{t-1}) - 1",
        "period_type": "quarterly",
        "version": "v1",
    },
    "ebit_yoy_growth": {
        "category": "growth",
        "description": "Year-over-Year EBIT Growth",
        "formula": "(EBIT_t / EBIT_{t-4}) - 1 [Qtr] or (EBIT_FY / EBIT_{FY-1}) - 1 [Annual]",
        "period_type": "both",
        "version": "v1",
    },
    "ebit_ttm_growth": {
        "category": "growth",
        "description": "Trailing 12-Month EBIT Growth",
        "formula": "(EBIT_TTM_t / EBIT_TTM_{t-4}) - 1",
        "period_type": "quarterly",
        "version": "v1",
    },
    "pat_qoq_growth": {
        "category": "growth",
        "description": "Quarter-over-Quarter Profit After Tax (Net Profit) Growth",
        "formula": "(PAT_t / PAT_{t-1}) - 1",
        "period_type": "quarterly",
        "version": "v1",
    },
    "pat_yoy_growth": {
        "category": "growth",
        "description": "Year-over-Year Profit After Tax (Net Profit) Growth",
        "formula": "(PAT_t / PAT_{t-4}) - 1 [Qtr] or (PAT_FY / PAT_{FY-1}) - 1 [Annual]",
        "period_type": "both",
        "version": "v1",
    },
    "pat_ttm_growth": {
        "category": "growth",
        "description": "Trailing 12-Month Profit After Tax Growth",
        "formula": "(PAT_TTM_t / PAT_TTM_{t-4}) - 1",
        "period_type": "quarterly",
        "version": "v1",
    },
    "eps_qoq_growth": {
        "category": "growth",
        "description": "Quarter-over-Quarter EPS Growth",
        "formula": "(EPS_t / EPS_{t-1}) - 1",
        "period_type": "quarterly",
        "version": "v1",
    },
    "eps_yoy_growth": {
        "category": "growth",
        "description": "Year-over-Year EPS Growth",
        "formula": "(EPS_t / EPS_{t-4}) - 1 [Qtr] or (EPS_FY / EPS_{FY-1}) - 1 [Annual]",
        "period_type": "both",
        "version": "v1",
    },
    "eps_ttm_growth": {
        "category": "growth",
        "description": "Trailing 12-Month EPS Growth",
        "formula": "(EPS_TTM_t / EPS_TTM_{t-4}) - 1",
        "period_type": "quarterly",
        "version": "v1",
    },

    # ====================================================
    # B. PROFITABILITY FEATURES (8)
    # ====================================================
    "gross_margin": {
        "category": "profitability",
        "description": "Gross Profit as a percentage of Revenue from Operations",
        "formula": "(Revenue - COGS) / Revenue",
        "period_type": "both",
        "version": "v1",
    },
    "ebitda_margin": {
        "category": "profitability",
        "description": "Operating Profitability before D&A and Interest as % of Revenue",
        "formula": "EBITDA / Revenue",
        "period_type": "both",
        "version": "v1",
    },
    "ebit_margin": {
        "category": "profitability",
        "description": "Operating Profitability (EBIT) as % of Revenue",
        "formula": "EBIT / Revenue",
        "period_type": "both",
        "version": "v1",
    },
    "pat_margin": {
        "category": "profitability",
        "description": "Net Profit Margin (PAT as % of Revenue)",
        "formula": "PAT / Revenue",
        "period_type": "both",
        "version": "v1",
    },
    "roe": {
        "category": "profitability",
        "description": "Return on Equity (Annualized PAT / Average Total Equity)",
        "formula": "PAT_annualized / Average_Total_Equity",
        "period_type": "both",
        "version": "v1",
    },
    "roce": {
        "category": "profitability",
        "description": "Return on Capital Employed (Annualized EBIT / Average Capital Employed)",
        "formula": "EBIT_annualized / (Average_Total_Assets - Average_Current_Liabilities)",
        "period_type": "both",
        "version": "v1",
    },
    "roa": {
        "category": "profitability",
        "description": "Return on Assets (Annualized PAT / Average Total Assets)",
        "formula": "PAT_annualized / Average_Total_Assets",
        "period_type": "both",
        "version": "v1",
    },
    "roic": {
        "category": "profitability",
        "description": "Return on Invested Capital (Annualized NOPAT / Average Invested Capital)",
        "formula": "NOPAT_annualized / (Total_Equity + Total_Debt - Total_Cash)",
        "period_type": "both",
        "version": "v1",
    },

    # ====================================================
    # C. LIQUIDITY & SOLVENCY (8)
    # ====================================================
    "current_ratio": {
        "category": "liquidity",
        "description": "Current Assets divided by Current Liabilities (Working Capital Health)",
        "formula": "Current_Assets / Current_Liabilities",
        "period_type": "both",
        "version": "v1",
    },
    "quick_ratio": {
        "category": "liquidity",
        "description": "Quick Ratio / Acid-Test ((Current Assets - Inventories) / Current Liabilities)",
        "formula": "(Current_Assets - Inventories) / Current_Liabilities",
        "period_type": "both",
        "version": "v1",
    },
    "cash_ratio": {
        "category": "liquidity",
        "description": "Cash Ratio (Total Cash & Bank & Current Investments / Current Liabilities)",
        "formula": "Total_Cash / Current_Liabilities",
        "period_type": "both",
        "version": "v1",
    },
    "debt_to_equity": {
        "category": "solvency",
        "description": "Total Borrowings divided by Total Shareholders' Equity",
        "formula": "(Borrowings_Current + Borrowings_Noncurrent) / Total_Equity",
        "period_type": "both",
        "version": "v1",
    },
    "debt_to_assets": {
        "category": "solvency",
        "description": "Total Debt divided by Total Assets",
        "formula": "(Borrowings_Current + Borrowings_Noncurrent) / Total_Assets",
        "period_type": "both",
        "version": "v1",
    },
    "net_debt_to_ebitda": {
        "category": "solvency",
        "description": "Net Debt divided by Annualized EBITDA",
        "formula": "(Total_Debt - Total_Cash) / EBITDA_annualized",
        "period_type": "both",
        "version": "v1",
    },
    "interest_coverage": {
        "category": "solvency",
        "description": "Interest Coverage Ratio (EBIT divided by Finance Costs)",
        "formula": "EBIT / Finance_Costs",
        "period_type": "both",
        "version": "v1",
    },
    "cash_to_debt": {
        "category": "solvency",
        "description": "Total Cash & Liquid Investments divided by Total Debt",
        "formula": "(Cash_Equivalents + Bank_Balances + Current_Investments) / Total_Debt",
        "period_type": "both",
        "version": "v1",
    },

    # ====================================================
    # D. CASH-FLOW QUALITY (7)
    # ====================================================
    "cfo_to_pat": {
        "category": "cash_flow_quality",
        "description": "Cash Flow from Operations relative to Accounting Net Profit",
        "formula": "CFO / PAT",
        "period_type": "both",
        "version": "v1",
    },
    "fcf": {
        "category": "cash_flow_quality",
        "description": "Free Cash Flow (CFO minus Capital Expenditures in ₹ INR)",
        "formula": "CFO - CapEx (Purchase of Fixed & Intangible Assets)",
        "period_type": "both",
        "version": "v1",
    },
    "fcf_to_pat": {
        "category": "cash_flow_quality",
        "description": "Free Cash Flow relative to Accounting Net Profit",
        "formula": "FCF / PAT",
        "period_type": "both",
        "version": "v1",
    },
    "cfo_margin": {
        "category": "cash_flow_quality",
        "description": "Operating Cash Flow as % of Revenue",
        "formula": "CFO / Revenue",
        "period_type": "both",
        "version": "v1",
    },
    "fcf_margin": {
        "category": "cash_flow_quality",
        "description": "Free Cash Flow as % of Revenue",
        "formula": "FCF / Revenue",
        "period_type": "both",
        "version": "v1",
    },
    "cfo_yoy_growth": {
        "category": "cash_flow_quality",
        "description": "Year-over-Year Growth in Operating Cash Flow",
        "formula": "(CFO_t / CFO_{t-1}) - 1",
        "period_type": "both",
        "version": "v1",
    },
    "fcf_yoy_growth": {
        "category": "cash_flow_quality",
        "description": "Year-over-Year Growth in Free Cash Flow",
        "formula": "(FCF_t / FCF_{t-1}) - 1",
        "period_type": "both",
        "version": "v1",
    },

    # ====================================================
    # E. OPERATING EFFICIENCY (5)
    # ====================================================
    "asset_turnover": {
        "category": "operating_efficiency",
        "description": "Asset Turnover Ratio (Annualized Revenue divided by Average Total Assets)",
        "formula": "Revenue_annualized / Average_Total_Assets",
        "period_type": "both",
        "version": "v1",
    },
    "receivable_days": {
        "category": "operating_efficiency",
        "description": "Days Sales Outstanding (Average Receivables / Annualized Revenue * 365)",
        "formula": "(Average_Trade_Receivables / Revenue_annualized) * 365",
        "period_type": "both",
        "version": "v1",
    },
    "inventory_days": {
        "category": "operating_efficiency",
        "description": "Days Inventory Outstanding (Average Inventory / Annualized COGS * 365)",
        "formula": "(Average_Inventories / COGS_annualized) * 365",
        "period_type": "both",
        "version": "v1",
    },
    "payable_days": {
        "category": "operating_efficiency",
        "description": "Days Payables Outstanding (Average Payables / Annualized COGS * 365)",
        "formula": "(Average_Trade_Payables / COGS_annualized) * 365",
        "period_type": "both",
        "version": "v1",
    },
    "cash_conversion_cycle": {
        "category": "operating_efficiency",
        "description": "Cash Conversion Cycle in Days (Receivable Days + Inventory Days - Payable Days)",
        "formula": "DSO + DIO - DPO",
        "period_type": "both",
        "version": "v1",
    },

    # ====================================================
    # F. VALUATION & MARKET-BASED RATIOS (11)
    # ====================================================
    "pe_ratio": {
        "category": "valuation",
        "description": "Price to Earnings Ratio (Point-in-Time Close Price / Annualized EPS)",
        "formula": "Price / EPS_annualized",
        "period_type": "both",
        "version": "v1",
    },
    "pb_ratio": {
        "category": "valuation",
        "description": "Price to Book Ratio (Point-in-Time Market Cap / Total Shareholders' Equity)",
        "formula": "(Price * Shares) / Total_Equity",
        "period_type": "both",
        "version": "v1",
    },
    "ps_ratio": {
        "category": "valuation",
        "description": "Price to Sales Ratio (Point-in-Time Market Cap / Annualized Revenue)",
        "formula": "(Price * Shares) / Revenue_annualized",
        "period_type": "both",
        "version": "v1",
    },
    "ev_to_ebitda": {
        "category": "valuation",
        "description": "Enterprise Value to EBITDA (EV / Annualized EBITDA)",
        "formula": "Enterprise_Value / EBITDA_annualized",
        "period_type": "both",
        "version": "v1",
    },
    "ev_to_ebit": {
        "category": "valuation",
        "description": "Enterprise Value to EBIT (EV / Annualized EBIT)",
        "formula": "Enterprise_Value / EBIT_annualized",
        "period_type": "both",
        "version": "v1",
    },
    "ev_to_sales": {
        "category": "valuation",
        "description": "Enterprise Value to Sales (EV / Annualized Revenue)",
        "formula": "Enterprise_Value / Revenue_annualized",
        "period_type": "both",
        "version": "v1",
    },
    "earnings_yield": {
        "category": "valuation",
        "description": "Earnings Yield (Annualized EPS / Point-in-Time Price = 1 / PE)",
        "formula": "EPS_annualized / Price",
        "period_type": "both",
        "version": "v1",
    },
    "fcf_yield": {
        "category": "valuation",
        "description": "Free Cash Flow Yield (Annualized FCF / Market Cap)",
        "formula": "FCF_annualized / Market_Cap",
        "period_type": "both",
        "version": "v1",
    },
    "dividend_yield": {
        "category": "valuation",
        "description": "Dividend Yield (Annualized Dividends Paid / Market Cap)",
        "formula": "Dividends_Paid_annualized / Market_Cap",
        "period_type": "both",
        "version": "v1",
    },
    "dividend_payout_ratio": {
        "category": "valuation",
        "description": "Dividend Payout Ratio (Annualized Dividends Paid / Annualized PAT)",
        "formula": "Dividends_Paid_annualized / PAT_annualized",
        "period_type": "both",
        "version": "v1",
    },
    "peg_ratio": {
        "category": "valuation",
        "description": "Price/Earnings to Growth Ratio (PE Ratio / (Annual PAT Growth * 100))",
        "formula": "PE_Ratio / (PAT_Growth_pct * 100)",
        "period_type": "both",
        "version": "v1",
    },
}


def get_fundamental_feature_names() -> List[str]:
    """Return all 54 registered fundamental feature names."""
    return list(FUNDAMENTAL_FEATURE_REGISTRY.keys())


def get_fundamental_feature_metadata(feature_name: str) -> Dict[str, Any]:
    """Retrieve metadata for a specific registered fundamental feature."""
    if feature_name not in FUNDAMENTAL_FEATURE_REGISTRY:
        raise KeyError(f"Feature '{feature_name}' not registered in Fundamental Feature Registry.")
    return FUNDAMENTAL_FEATURE_REGISTRY[feature_name]
