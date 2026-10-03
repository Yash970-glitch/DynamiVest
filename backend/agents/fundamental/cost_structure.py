"""
P&L Cost Structure & Operating Leverage Analyzer

Deconstructs revenue into expense drivers:
COGS, Employee Benefits, SG&A, Depreciation, Finance Costs, and Taxes.
Evaluates operating leverage (% delta EBIT / % delta Revenue).
"""

from typing import Dict, Any, Optional, Tuple, List
import pandas as pd
import numpy as np

from backend.agents.fundamental.schema import (
    CostStructureAndMargins,
    DataDiagnosticRequest,
)


class CostStructureAnalyzer:
    """
    Deconstructs expense ratios and operating leverage dynamics.
    """

    @classmethod
    def analyze(
        cls,
        df_inc_annual: pd.DataFrame,
        is_financial: bool = False,
    ) -> Tuple[CostStructureAndMargins, List[DataDiagnosticRequest]]:
        """
        Analyze multi-period cost structure evolution and operating leverage.
        """
        diagnostic_requests: List[DataDiagnosticRequest] = []

        if df_inc_annual.empty:
            return cls._empty_cost_structure("P&L statements unavailable."), diagnostic_requests

        latest = df_inc_annual.iloc[-1]
        prev = df_inc_annual.iloc[-2] if len(df_inc_annual) > 1 else latest

        rev_t = cls._float(latest.get("revenue_from_operations")) or 0.0
        rev_prev = cls._float(prev.get("revenue_from_operations")) or 0.0

        if rev_t <= 0:
            return cls._empty_cost_structure("Revenue is zero or negative."), diagnostic_requests

        # Extract Expense Items
        materials_t = (
            (cls._float(latest.get("cost_of_materials_consumed")) or 0.0)
            + (cls._float(latest.get("purchases_of_stock_in_trade")) or 0.0)
            + (cls._float(latest.get("changes_in_inventories")) or 0.0)
        )
        emp_t = cls._float(latest.get("employee_benefit_expense")) or 0.0
        depr_t = cls._float(latest_inc := latest.get("depreciation_and_amortisation")) or 0.0
        fin_t = cls._float(latest.get("finance_costs")) or 0.0
        other_exp_t = cls._float(latest.get("other_expenses")) or 0.0
        pbt_t = cls._float(latest.get("profit_before_tax")) or 0.0
        tax_t = cls._float(latest.get("tax_expense")) or 0.0

        # Prior Year Expenses
        materials_prev = (
            (cls._float(prev.get("cost_of_materials_consumed")) or 0.0)
            + (cls._float(prev.get("purchases_of_stock_in_trade")) or 0.0)
            + (cls._float(prev.get("changes_in_inventories")) or 0.0)
        )
        emp_prev = cls._float(prev.get("employee_benefit_expense")) or 0.0
        depr_prev = cls._float(prev.get("depreciation_and_amortisation")) or 0.0
        fin_prev = cls._float(prev.get("finance_costs")) or 0.0
        other_exp_prev = cls._float(prev.get("other_expenses")) or 0.0
        pbt_prev = cls._float(prev.get("profit_before_tax")) or 0.0
        tax_prev = cls._float(prev.get("tax_expense")) or 0.0

        ebit_t = pbt_t + fin_t
        ebit_prev = pbt_prev + fin_prev

        # Ratios as % of Revenue
        cogs_pct = (materials_t / rev_t) if not is_financial and materials_t > 0 else 0.0
        emp_pct = emp_t / rev_t if emp_t > 0 else 0.0
        other_pct = other_exp_t / rev_t if other_exp_t > 0 else 0.0
        depr_pct = depr_t / rev_t if depr_t > 0 else 0.0
        tax_rate = (tax_t / pbt_t) if pbt_t > 0 else 0.0
        fin_pct = (fin_t / ebit_t) if ebit_t > 0 else 0.0

        # Prior ratios
        cogs_pct_prev = (materials_prev / rev_prev) if (rev_prev > 0 and materials_prev > 0) else 0.0
        emp_pct_prev = (emp_prev / rev_prev) if rev_prev > 0 and emp_prev > 0 else 0.0
        other_pct_prev = (other_exp_prev / rev_prev) if rev_prev > 0 and other_exp_prev > 0 else 0.0

        # Operating Leverage Calculation
        rev_growth = (rev_t - rev_prev) / rev_prev if rev_prev > 0 else 0.0
        ebit_growth = (ebit_t - ebit_prev) / abs(ebit_prev) if ebit_prev != 0 else 0.0

        op_leverage = None
        if abs(rev_growth) > 0.03:
            op_leverage = ebit_growth / rev_growth

        drivers = []
        headwinds = []

        # Analyze Cost Shifts
        if emp_pct > 0 and emp_pct < emp_pct_prev - 0.01:
            drivers.append(f"Employee cost efficiency: dropped from {emp_pct_prev*100:.1f}% to {emp_pct*100:.1f}% of revenue.")
        elif emp_pct > emp_pct_prev + 0.015:
            headwinds.append(f"Rising employee expense ratio: increased to {emp_pct*100:.1f}% of revenue (vs {emp_pct_prev*100:.1f}% prior).")

        if cogs_pct > 0 and cogs_pct < cogs_pct_prev - 0.015:
            drivers.append(f"Input cost moderation: Raw materials/COGS improved from {cogs_pct_prev*100:.1f}% to {cogs_pct*100:.1f}% of sales.")
        elif cogs_pct > cogs_pct_prev + 0.02:
            headwinds.append(f"Raw material inflation: COGS expanded to {cogs_pct*100:.1f}% of revenue.")

        if other_pct > 0 and other_pct < other_pct_prev - 0.01:
            drivers.append(f"SG&A / operating overhead rationalization: reduced to {other_pct*100:.1f}% of sales.")
        elif other_pct > other_pct_prev + 0.015:
            headwinds.append(f"Elevated other operating overheads ({other_pct*100:.1f}% of sales).")

        if op_leverage is not None and op_leverage > 1.2 and rev_growth > 0:
            drivers.append(f"Positive operating leverage ({op_leverage:.2f}x): EBIT growth (+{ebit_growth*100:.1f}%) significantly outpaced revenue growth (+{rev_growth*100:.1f}%).")
        elif op_leverage is not None and op_leverage < 0.8 and rev_growth > 0:
            headwinds.append(f"Negative operating leverage ({op_leverage:.2f}x): Operating costs expanded faster than top-line revenue.")

        if fin_pct > 0.35:
            headwinds.append(f"High interest burden: Finance costs consume {fin_pct*100:.1f}% of operating EBIT.")

        # Summary Narrative
        if len(drivers) > len(headwinds):
            summary = (
                f"Strong cost discipline and operating leverage. Core margins are supported by "
                f"{'; '.join(drivers[:2])}."
            )
        elif len(headwinds) > len(drivers):
            summary = (
                f"Margin compression headwinds observed, driven primarily by "
                f"{'; '.join(headwinds[:2])}."
            )
        else:
            summary = "Stable cost structure with balanced input, personnel, and overhead expenses."

        cost_struct = CostStructureAndMargins(
            cogs_to_revenue_pct=round(cogs_pct, 4) if cogs_pct > 0 else None,
            employee_cost_to_revenue_pct=round(emp_pct, 4) if emp_pct > 0 else None,
            other_expenses_to_revenue_pct=round(other_pct, 4) if other_pct > 0 else None,
            depreciation_to_revenue_pct=round(depr_pct, 4) if depr_pct > 0 else None,
            finance_cost_to_ebit_pct=round(fin_pct, 4) if fin_pct > 0 else None,
            effective_tax_rate_pct=round(tax_rate, 4) if tax_rate > 0 else None,
            operating_leverage_factor=round(op_leverage, 2) if op_leverage is not None else None,
            margin_expansion_drivers=drivers,
            margin_headwinds=headwinds,
            margin_sustainability_summary=summary,
        )

        return cost_struct, diagnostic_requests

    @classmethod
    def _empty_cost_structure(cls, reason: str) -> CostStructureAndMargins:
        return CostStructureAndMargins(margin_sustainability_summary=reason)

    @staticmethod
    def _float(val: Any) -> Optional[float]:
        if val is None or pd.isna(val):
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None
