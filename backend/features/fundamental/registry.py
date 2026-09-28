"""
Fundamental Feature Registry

Defines official metadata, formula specifications, lookback requirements,
and versioning for the 32 approved V1 Fundamental Features across 5 groups:
Growth, Profitability, Financial Strength, Cash Flow Quality, and Operating Efficiency.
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
    # B. PROFITABILITY FEATURES (7)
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

    # ====================================================
    # C. FINANCIAL STRENGTH (5)
    # ====================================================
    "debt_to_equity": {
        "category": "financial_strength",
        "description": "Total Borrowings divided by Total Shareholders' Equity",
        "formula": "(Borrowings_Current + Borrowings_Noncurrent) / Total_Equity",
        "period_type": "both",
        "version": "v1",
    },
    "net_debt_to_ebitda": {
        "category": "financial_strength",
        "description": "Net Debt divided by Annualized EBITDA",
        "formula": "(Total_Debt - Total_Cash) / EBITDA_annualized",
        "period_type": "both",
        "version": "v1",
    },
    "interest_coverage": {
        "category": "financial_strength",
        "description": "Interest Coverage Ratio (EBIT divided by Finance Costs)",
        "formula": "EBIT / Finance_Costs",
        "period_type": "both",
        "version": "v1",
    },
    "current_ratio": {
        "category": "financial_strength",
        "description": "Current Assets divided by Current Liabilities (Working Capital Health)",
        "formula": "Current_Assets / Current_Liabilities",
        "period_type": "both",
        "version": "v1",
    },
    "cash_to_debt": {
        "category": "financial_strength",
        "description": "Total Cash & Liquid Investments divided by Total Debt",
        "formula": "(Cash_Equivalents + Bank_Balances + Current_Investments) / Total_Debt",
        "period_type": "both",
        "version": "v1",
    },

    # ====================================================
    # D. CASH-FLOW QUALITY (6)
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
    # E. OPERATING EFFICIENCY (4)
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
}


def get_fundamental_feature_names() -> List[str]:
    """Return all 32 registered fundamental feature names."""
    return list(FUNDAMENTAL_FEATURE_REGISTRY.keys())


def get_fundamental_feature_metadata(feature_name: str) -> Dict[str, Any]:
    """Retrieve metadata for a specific registered fundamental feature."""
    if feature_name not in FUNDAMENTAL_FEATURE_REGISTRY:
        raise KeyError(f"Feature '{feature_name}' not registered in Fundamental Feature Registry.")
    return FUNDAMENTAL_FEATURE_REGISTRY[feature_name]
