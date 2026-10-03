"""
Forensic Accounting & Earnings Quality Engine

Calculates:
- 9-Point Piotroski F-Score (Profitability, Leverage, Liquidity, Operating Efficiency)
- Sloan Accrual Quality Metric: (PAT - CFO) / Total Assets
- Revenue vs Cash Flow from Operations (CFO) divergence checks
- Trade Receivables & Inventory buildup anomalies
- Excessive non-operating Other Income reliance
"""

from typing import Dict, Any, Optional, Tuple, List
import pandas as pd
import numpy as np

from backend.agents.fundamental.schema import (
    PiotroskiFScore,
    ForensicAccountingChecks,
)


class ForensicAccountingAnalyzer:
    """
    Forensic accounting, earnings quality, and anomaly detection analyzer.
    """

    @classmethod
    def analyze(
        cls,
        df_inc_annual: pd.DataFrame,
        df_bal_annual: pd.DataFrame,
        df_cf_annual: pd.DataFrame,
        df_feat_annual: pd.DataFrame,
        is_financial: bool = False,
    ) -> ForensicAccountingChecks:
        """
        Run full forensic quality analysis across available multi-year financial statements.
        """
        red_flags: List[str] = []
        positive_signals: List[str] = []

        if df_inc_annual.empty or len(df_inc_annual) < 1:
            return cls._empty_checks()

        latest_inc = df_inc_annual.iloc[-1]
        prev_inc = df_inc_annual.iloc[-2] if len(df_inc_annual) > 1 else latest_inc

        latest_bal = df_bal_annual.iloc[-1] if not df_bal_annual.empty else pd.Series()
        prev_bal = df_bal_annual.iloc[-2] if len(df_bal_annual) > 1 else latest_bal

        latest_cf = df_cf_annual.iloc[-1] if not df_cf_annual.empty else pd.Series()
        prev_cf = df_cf_annual.iloc[-2] if len(df_cf_annual) > 1 else latest_cf

        latest_feat = df_feat_annual.iloc[-1] if not df_feat_annual.empty else pd.Series()
        prev_feat = df_feat_annual.iloc[-2] if len(df_feat_annual) > 1 else latest_feat

        # Extract P&L
        rev_t = cls._float(latest_inc.get("revenue_from_operations")) or 0.0
        rev_prev = cls._float(prev_inc.get("revenue_from_operations")) or 0.0
        pbt_t = cls._float(latest_inc.get("profit_before_tax")) or 0.0
        tax_t = cls._float(latest_inc.get("tax_expense")) or 0.0
        pat_t = pbt_t - tax_t

        pbt_prev = cls._float(prev_inc.get("profit_before_tax")) or 0.0
        tax_prev = cls._float(prev_inc.get("tax_expense")) or 0.0
        pat_prev = pbt_prev - tax_prev

        other_income_t = cls._float(latest_inc.get("other_income")) or 0.0

        # Extract Balance Sheet
        assets_t = cls._float(latest_bal.get("total_assets")) or 1.0
        assets_prev = cls._float(prev_bal.get("total_assets")) or 1.0
        debt_t = (cls._float(latest_bal.get("borrowings_current")) or 0.0) + (cls._float(latest_bal.get("borrowings_noncurrent")) or 0.0)
        debt_prev = (cls._float(prev_bal.get("borrowings_current")) or 0.0) + (cls._float(prev_bal.get("borrowings_noncurrent")) or 0.0)
        rec_t = cls._float(latest_bal.get("trade_receivables_current")) or 0.0
        rec_prev = cls._float(prev_bal.get("trade_receivables_current")) or 0.0
        inv_t = cls._float(latest_bal.get("inventories")) or 0.0
        inv_prev = cls._float(prev_bal.get("inventories")) or 0.0

        # Extract Cash Flow
        cfo_t = cls._float(latest_cf.get("cash_flows_from_operating_activities"))
        cfo_prev = cls._float(prev_cf.get("cash_flows_from_operating_activities"))

        # Features
        roa_t = cls._float(latest_feat.get("roa")) or (pat_t / assets_t)
        roa_prev = cls._float(prev_feat.get("roa")) or (pat_prev / assets_prev)
        cr_t = cls._float(latest_feat.get("current_ratio")) or 1.0
        cr_prev = cls._float(prev_feat.get("current_ratio")) or 1.0
        gm_t = cls._float(latest_feat.get("gross_margin")) or 0.0
        gm_prev = cls._float(prev_feat.get("gross_margin")) or 0.0
        at_t = cls._float(latest_feat.get("asset_turnover")) or (rev_t / assets_t)
        at_prev = cls._float(prev_feat.get("asset_turnover")) or (rev_prev / assets_prev)

        shares_t = cls._float(latest_inc.get("diluted_outstanding_shares")) or 1.0
        shares_prev = cls._float(prev_inc.get("diluted_outstanding_shares")) or 1.0

        # ---------------------------------------------------------------------
        # 1. 9-Point Piotroski F-Score Calculation
        # ---------------------------------------------------------------------
        # Profitability (4 points)
        p1 = bool(roa_t > 0)
        p2 = bool(cfo_t is not None and cfo_t > 0)
        p3 = bool(roa_t > roa_prev)
        p4 = bool(cfo_t is not None and cfo_t > pat_t)

        # Leverage, Liquidity, Source of Funds (3 points)
        lev_t = debt_t / assets_t if assets_t > 0 else 0.0
        lev_prev = debt_prev / assets_prev if assets_prev > 0 else 0.0
        p5 = bool(lev_t <= lev_prev)
        p6 = bool(cr_t >= cr_prev)
        p7 = bool(shares_t <= (shares_prev * 1.02))  # <= 2% dilution buffer

        # Operating Efficiency (2 points)
        p8 = bool(gm_t >= (gm_prev - 0.005))
        p9 = bool(at_t >= (at_prev - 0.01))

        if is_financial:
            # Adjust Piotroski for Banks/NBFCs (Gross margin and Current ratio not applicable)
            p6 = True
            p8 = True

        f_score = sum([p1, p2, p3, p4, p5, p6, p7, p8, p9])
        if f_score >= 8:
            f_class = "Strong Fundamental Health (Score 8-9)"
        elif f_score >= 5:
            f_class = "Moderate Fundamental Health (Score 5-7)"
        else:
            f_class = "Weak / Deteriorating Financial Health (Score 0-4)"

        failed_items = []
        if not p1: failed_items.append("Negative ROA")
        if not p2: failed_items.append("Negative Operating Cash Flow")
        if not p3: failed_items.append("ROA Decreased YoY")
        if not p4: failed_items.append("Operating Cash Flow Lagged Net Income")
        if not p5: failed_items.append("Higher Balance Sheet Leverage")
        if not p6: failed_items.append("Lower Current Ratio")
        if not p7: failed_items.append("Share Dilution >2%")
        if not p8: failed_items.append("Gross Margin Compression")
        if not p9: failed_items.append("Asset Turnover Declined")

        if not failed_items:
            pio_summary = f"Company satisfies all 9 of 9 Piotroski financial health criteria."
        else:
            pio_summary = f"Company satisfies {f_score} of 9 Piotroski criteria. Unmet: {', '.join(failed_items)}."

        piotroski = PiotroskiFScore(
            total_score=f_score,
            positive_roa=p1,
            positive_cfo=p2,
            roa_increasing=p3,
            cfo_greater_than_pat=p4,
            lower_leverage=p5,
            higher_current_ratio=p6,
            no_share_dilution=p7,
            higher_gross_margin=p8,
            higher_asset_turnover=p9,
            health_classification=f_class,
            evaluation_summary=pio_summary,
        )

        # ---------------------------------------------------------------------
        # 2. Sloan Accrual Ratio: (PAT - CFO) / Total Assets
        # ---------------------------------------------------------------------
        if cfo_t is not None and assets_t > 0:
            sloan_ratio = float((pat_t - cfo_t) / assets_t)
            if sloan_ratio < -0.02:
                accrual_qual = "High Quality (Strong Cash Generation Exceeds Net Income)"
                positive_signals.append("Operating cash flow significantly exceeds reported net profit (Negative Accruals).")
            elif sloan_ratio <= 0.05:
                accrual_qual = "Normal / Balanced Earnings Quality"
            else:
                accrual_qual = "Warning: Accrual-Heavy Earnings (Low Cash Conversion)"
                red_flags.append(
                    f"Sloan Accrual Ratio is elevated at {sloan_ratio*100:+.1f}%, indicating accounting profits are running ahead of cash realization."
                )
        else:
            sloan_ratio = None
            accrual_qual = "Cash Flow Data Unavailable"

        # ---------------------------------------------------------------------
        # 3. Revenue vs CFO Divergence Warning
        # ---------------------------------------------------------------------
        rev_growth = (rev_t - rev_prev) / rev_prev if rev_prev > 0 else 0.0
        cfo_growth = ((cfo_t - cfo_prev) / abs(cfo_prev)) if (cfo_t is not None and cfo_prev is not None and cfo_prev != 0) else 0.0

        rev_cfo_div = False
        if rev_growth > 0.10 and cfo_growth < -0.15 and cfo_t is not None:
            rev_cfo_div = True
            red_flags.append(
                f"Revenue expanded by {rev_growth*100:+.1f}% while Operating Cash Flow contracted by {cfo_growth*100:+.1f}%."
            )

        # ---------------------------------------------------------------------
        # 4. Receivables vs Revenue Growth Check
        # ---------------------------------------------------------------------
        rec_growth = (rec_t - rec_prev) / rec_prev if rec_prev > 0 else 0.0
        rec_div = False
        if not is_financial and rec_growth > 0.20 and rec_growth > (rev_growth * 1.75) and rev_growth > 0:
            rec_div = True
            red_flags.append(
                f"Trade Receivables grew aggressively (+{rec_growth*100:.1f}%) significantly outpacing revenue growth (+{rev_growth*100:.1f}%)."
            )

        # ---------------------------------------------------------------------
        # 5. Inventory Buildup Check
        # ---------------------------------------------------------------------
        inv_growth = (inv_t - inv_prev) / inv_prev if inv_prev > 0 else 0.0
        inv_buildup = False
        if not is_financial and inv_growth > 0.25 and inv_growth > (rev_growth * 2.0) and rev_growth > 0:
            inv_buildup = True
            red_flags.append(
                f"Inventory increased by +{inv_growth*100:.1f}%, materially faster than sales growth (+{rev_growth*100:.1f}%)."
            )

        # ---------------------------------------------------------------------
        # 6. Other Income Reliance
        # ---------------------------------------------------------------------
        other_inc_pbt_pct = (other_income_t / pbt_t) if (pbt_t > 0 and other_income_t > 0) else 0.0
        excessive_other_inc = False
        if other_inc_pbt_pct >= 0.25:
            excessive_other_inc = True
            red_flags.append(
                f"High reliance on non-operating Other Income ({other_inc_pbt_pct*100:.1f}% of Profit Before Tax)."
            )

        # Compile Positive Signals
        if p1 and p2 and p4:
            positive_signals.append("Consistently profitable with robust positive operating cash flows exceeding accounting net income.")
        if p5 and debt_t <= 0.05 * assets_t:
            positive_signals.append("Virtually debt-free balance sheet with zero structural leverage risk.")
        if f_score >= 8:
            positive_signals.append(f"Outstanding Piotroski F-Score ({f_score}/9) reflecting comprehensive financial health.")

        return ForensicAccountingChecks(
            piotroski=piotroski,
            sloan_accrual_ratio=round(sloan_ratio, 4) if sloan_ratio is not None else None,
            accrual_quality=accrual_qual,
            revenue_cfo_divergence_warning=rev_cfo_div,
            receivables_growth_vs_revenue_warning=rec_div,
            inventory_buildup_warning=inv_buildup,
            excessive_other_income_reliance=excessive_other_inc,
            other_income_to_pbt_pct=round(other_inc_pbt_pct, 4) if other_inc_pbt_pct else None,
            red_flags=red_flags,
            positive_quality_signals=positive_signals,
        )

    @classmethod
    def _empty_checks(cls) -> ForensicAccountingChecks:
        dummy_p = PiotroskiFScore(
            total_score=0,
            positive_roa=False,
            positive_cfo=False,
            roa_increasing=False,
            cfo_greater_than_pat=False,
            lower_leverage=False,
            higher_current_ratio=False,
            no_share_dilution=False,
            higher_gross_margin=False,
            higher_asset_turnover=False,
            health_classification="Insufficient Data",
        )
        return ForensicAccountingChecks(piotroski=dummy_p)

    @staticmethod
    def _float(val: Any) -> Optional[float]:
        if val is None or pd.isna(val):
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None
