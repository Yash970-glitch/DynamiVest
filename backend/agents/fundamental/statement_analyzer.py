"""
Financial Statement Trajectory & DuPont Analyzer

Analyzes multi-year financial statements:
- Multi-period growth trajectories and margin trends
- Operating profit vs non-operating income attribution
- 3-Way & 5-Way DuPont Return on Equity (ROE) decomposition
"""

from typing import Dict, Any, Optional, Tuple, List
import pandas as pd
import numpy as np

from backend.agents.fundamental.schema import DuPontAnalysis


class StatementAnalyzer:
    """
    Evaluates multi-period financial trajectories and DuPont driver decomposition.
    """

    @classmethod
    def compute_dupont_analysis(
        cls,
        df_inc_annual: pd.DataFrame,
        df_bal_annual: pd.DataFrame,
    ) -> DuPontAnalysis:
        """
        Decompose Return on Equity into 3-way and 5-way DuPont components using the latest annual data.
        """
        if df_inc_annual.empty or df_bal_annual.empty:
            return DuPontAnalysis()

        latest_inc = df_inc_annual.iloc[-1]
        latest_bal = df_bal_annual.iloc[-1]

        # Extract line items
        rev = cls._float(latest_inc.get("revenue_from_operations"))
        ebit = cls._float(latest_inc.get("profit_before_tax"))
        fin = cls._float(latest_inc.get("finance_costs", 0.0)) or 0.0
        pbt = cls._float(latest_inc.get("profit_before_tax"))
        tax = cls._float(latest_inc.get("tax_expense", 0.0)) or 0.0
        
        # In Indian financials EBIT = PBT + Finance Costs
        if pbt is not None:
            ebit = pbt + fin
            pat = pbt - tax
        else:
            pat = None

        tot_assets = cls._float(latest_bal.get("total_assets"))
        tot_equity = cls._float(latest_bal.get("total_equity"))

        if not rev or rev <= 0 or not tot_assets or tot_assets <= 0 or not tot_equity or tot_equity <= 0 or pat is None:
            return DuPontAnalysis()

        # 3-Way DuPont Components
        net_margin = pat / rev
        asset_turnover = rev / tot_assets
        leverage = tot_assets / tot_equity
        roe_calc = net_margin * asset_turnover * leverage

        # 5-Way DuPont Components
        tax_burden = (pat / pbt) if (pbt and pbt > 0) else 1.0
        interest_burden = (pbt / ebit) if (ebit and ebit > 0) else 1.0
        operating_margin = (ebit / rev) if (rev and rev > 0) else 0.0

        # Determine Primary Driver of ROE
        # If leverage > 2.5 and asset turnover < 0.8, leverage driven; if net_margin > 0.15, margin driven
        if leverage > 3.0 and net_margin < 0.08:
            primary_driver = "Financial Leverage Driven (High Debt Reliance)"
        elif net_margin >= 0.18:
            primary_driver = "High Net Profit Margin Driven (Pricing Power / Moat)"
        elif asset_turnover >= 1.50:
            primary_driver = "Asset Velocity Driven (High Operating Efficiency)"
        else:
            primary_driver = "Balanced Operating Margin & Asset Utilization"

        return DuPontAnalysis(
            net_profit_margin=round(float(net_margin), 4),
            asset_turnover=round(float(asset_turnover), 4),
            financial_leverage=round(float(leverage), 4),
            tax_burden=round(float(tax_burden), 4),
            interest_burden=round(float(interest_burden), 4),
            operating_margin=round(float(operating_margin), 4),
            calculated_roe=round(float(roe_calc), 4),
            primary_roe_driver=primary_driver,
        )

    @staticmethod
    def _float(val: Any) -> Optional[float]:
        if val is None or pd.isna(val):
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None
