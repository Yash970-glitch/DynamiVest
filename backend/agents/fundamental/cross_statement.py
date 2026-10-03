"""
Cross-Statement Consistency Triangulation Engine

Validates the logical consistency across P&L, Balance Sheet, and Cash Flow:
1. Revenue vs Receivables vs CFO Alignment (Uncollected revenue detection)
2. Profitability vs Balance Sheet Debt Reduction / Cash Accumulation
3. Capex vs PPE Expansion vs Borrowings (Organic vs Debt-Financed Expansion)
4. Working Capital Drain & Cash Realization
"""

from typing import Dict, Any, Optional, Tuple, List
import pandas as pd
import numpy as np

from backend.agents.fundamental.schema import (
    CrossStatementTriangulation,
    DataDiagnosticRequest,
)


class CrossStatementTriangulator:
    """
    Cross-checks accounting statements for economic consistency and data integrity.
    """

    @classmethod
    def analyze(
        cls,
        df_inc_annual: pd.DataFrame,
        df_bal_annual: pd.DataFrame,
        df_cf_annual: pd.DataFrame,
        is_financial: bool = False,
    ) -> Tuple[CrossStatementTriangulation, List[DataDiagnosticRequest]]:
        """
        Run multi-statement triangulation checks across latest two annual periods.
        """
        flags: List[str] = []
        diagnostics: List[DataDiagnosticRequest] = []
        consistency_score = 100.0

        if df_inc_annual.empty or df_bal_annual.empty:
            return cls._empty_triangulation("Financial statements incomplete for triangulation."), diagnostics

        latest_inc = df_inc_annual.iloc[-1]
        prev_inc = df_inc_annual.iloc[-2] if len(df_inc_annual) > 1 else latest_inc

        latest_bal = df_bal_annual.iloc[-1]
        prev_bal = df_bal_annual.iloc[-2] if len(df_bal_annual) > 1 else latest_bal

        latest_cf = df_cf_annual.iloc[-1] if not df_cf_annual.empty else pd.Series()
        prev_cf = df_cf_annual.iloc[-2] if len(df_cf_annual) > 1 else latest_cf

        # Extract P&L
        rev_t = cls._float(latest_inc.get("revenue_from_operations")) or 0.0
        rev_prev = cls._float(prev_inc.get("revenue_from_operations")) or 0.0
        pbt_t = cls._float(latest_inc.get("profit_before_tax")) or 0.0
        tax_t = cls._float(latest_inc.get("tax_expense")) or 0.0
        pat_t = pbt_t - tax_t

        # Extract Balance Sheet
        rec_t = (cls._float(latest_bal.get("trade_receivables_current")) or 0.0) + (cls._float(latest_bal.get("trade_receivables_noncurrent")) or 0.0)
        rec_prev = (cls._float(prev_bal.get("trade_receivables_current")) or 0.0) + (cls._float(prev_bal.get("trade_receivables_noncurrent")) or 0.0)

        inv_t = cls._float(latest_bal.get("inventories")) or 0.0
        inv_prev = cls._float(prev_bal.get("inventories")) or 0.0

        ppe_t = (cls._float(latest_bal.get("property_plant_equipment")) or 0.0) + (cls._float(latest_bal.get("capital_work_in_progress")) or 0.0)
        ppe_prev = (cls._float(prev_bal.get("property_plant_equipment")) or 0.0) + (cls._float(prev_bal.get("capital_work_in_progress")) or 0.0)

        cash_t = (cls._float(latest_bal.get("cash_and_cash_equivalents")) or 0.0) + (cls._float(latest_bal.get("other_bank_balances")) or 0.0) + (cls._float(latest_bal.get("current_investments")) or 0.0)
        cash_prev = (cls._float(prev_bal.get("cash_and_cash_equivalents")) or 0.0) + (cls._float(prev_bal.get("other_bank_balances")) or 0.0) + (cls._float(prev_bal.get("current_investments")) or 0.0)

        debt_t = (cls._float(latest_bal.get("borrowings_current")) or 0.0) + (cls._float(latest_bal.get("borrowings_noncurrent")) or 0.0)
        debt_prev = (cls._float(prev_bal.get("borrowings_current")) or 0.0) + (cls._float(prev_bal.get("borrowings_noncurrent")) or 0.0)

        # Extract Cash Flow
        cfo_t = cls._float(latest_cf.get("cash_flows_from_operating_activities")) if not latest_cf.empty else None
        capex_t = (cls._float(latest_cf.get("purchase_of_ppe")) or 0.0) if not latest_cf.empty else 0.0

        # Calculations
        rev_growth = (rev_t - rev_prev) / rev_prev if rev_prev > 0 else 0.0
        rec_growth = (rec_t - rec_prev) / rec_prev if rec_prev > 0 else 0.0
        inv_growth = (inv_t - inv_prev) / inv_prev if inv_prev > 0 else 0.0
        ppe_growth = (ppe_t - ppe_prev) / ppe_prev if ppe_prev > 0 else 0.0
        debt_change = debt_t - debt_prev
        cash_change = cash_t - cash_prev

        # ---------------------------------------------------------------------
        # 1. Revenue vs Receivables vs CFO Alignment Check
        # ---------------------------------------------------------------------
        if not is_financial and rec_growth > 0.25 and rec_growth > (rev_growth * 1.8) and rev_growth > 0:
            rev_rec_state = "Divergence Warning"
            consistency_score -= 15.0
            flags.append(
                f"Aggressive receivables growth (+{rec_growth*100:.1f}%) far outpaced revenue growth (+{rev_growth*100:.1f}%), indicating uncollected billings."
            )
            diagnostics.append(
                DataDiagnosticRequest(
                    request_type="verification",
                    item="trade_receivables_buildup",
                    reason="Trade receivables grew significantly faster than revenue.",
                    checks_required=["customer_concentration", "aging_schedule", "bad_debt_provisions"],
                    severity="high",
                )
            )
        elif not is_financial and cfo_t is not None and cfo_t < (0.50 * pat_t) and pat_t > 0:
            rev_rec_state = "Watch"
            consistency_score -= 10.0
            flags.append("Operating cash flow is lagging reported net income, reflecting delayed customer collections.")
        else:
            rev_rec_state = "Consistent"
            flags.append("Revenue recognition aligns cleanly with balance sheet receivables and cash collections.")

        # ---------------------------------------------------------------------
        # 2. Profitability vs Debt Reduction / Cash Accumulation
        # ---------------------------------------------------------------------
        if pat_t > 0 and cfo_t is not None and cfo_t > 0:
            if debt_change <= 0 and cash_change >= 0:
                profit_debt_state = "Cash-Backed Compounder (Deleveraging & Cash Accumulation)"
                flags.append("Profits successfully translated into net debt reduction and cash reserve accumulation.")
            elif debt_change <= 0:
                profit_debt_state = "Deleveraging / Shareholder Return"
                flags.append("Operating cash flow was directed toward debt repayment and dividend distributions.")
            else:
                profit_debt_state = "Growth Reinvestment / Debt Expansion"
        else:
            profit_debt_state = "Subdued Cash Flow / Gearing Increase"

        # ---------------------------------------------------------------------
        # 3. PPE Expansion vs Capex & Debt Financing
        # ---------------------------------------------------------------------
        if not is_financial and ppe_growth > 0.15:
            if debt_change > (0.50 * (ppe_t - ppe_prev)):
                capex_debt_state = "Debt-Financed Capacity Expansion"
                flags.append(f"Fixed asset expansion (+{ppe_growth*100:.1f}%) was largely financed via new debt borrowings.")
            else:
                capex_debt_state = "Organically Self-Funded Capacity Expansion"
                flags.append(f"Fixed asset expansion (+{ppe_growth*100:.1f}%) was funded entirely from internal operational cash flows.")
        else:
            capex_debt_state = "Maintenance / Asset-Light Operations"

        # ---------------------------------------------------------------------
        # 4. Working Capital Trend
        # ---------------------------------------------------------------------
        if not is_financial and inv_growth > 0.30 and inv_growth > (rev_growth * 2.0) and rev_growth > 0:
            wc_trend = "Working Capital Drain (Inventory Accumulation)"
            consistency_score -= 10.0
            flags.append(f"Inventory surged (+{inv_growth*100:.1f}%) materially ahead of sales (+{rev_growth*100:.1f}%).")
        else:
            wc_trend = "Stable / Efficient Working Capital Cycle"

        consistency_score = float(np.clip(consistency_score, 20.0, 100.0))

        triangulation = CrossStatementTriangulation(
            revenue_receivables_cfo_state=rev_rec_state,
            profit_cash_debt_state=profit_debt_state,
            capex_asset_debt_state=capex_debt_state,
            working_capital_trend=wc_trend,
            triangulation_flags=flags,
            consistency_score=round(consistency_score, 1),
        )

        return triangulation, diagnostics

    @classmethod
    def _empty_triangulation(cls, reason: str) -> CrossStatementTriangulation:
        return CrossStatementTriangulation(
            revenue_receivables_cfo_state="Data Incomplete",
            profit_cash_debt_state="Data Incomplete",
            capex_asset_debt_state="Data Incomplete",
            working_capital_trend="Data Incomplete",
            triangulation_flags=[reason],
            consistency_score=50.0,
        )

    @staticmethod
    def _float(val: Any) -> Optional[float]:
        if val is None or pd.isna(val):
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None
