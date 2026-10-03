"""
Cash Conversion Bridge & Free Cash Flow Engine

Reconciles accounting profit to hard cash generation:
PAT -> Non-Cash Adjustments -> Working Capital Changes -> CFO -> Capex -> FCF
"""

from typing import Dict, Any, Optional, Tuple, List
import pandas as pd
import numpy as np

from backend.agents.fundamental.schema import (
    CashConversionBridge,
    DataDiagnosticRequest,
)
from backend.agents.fundamental.formatting import (
    format_inr_currency,
    format_capex,
)


class CashFlowBridgeEngine:
    """
    Evaluates step-by-step cash flow generation and profit conversion efficiency.
    """

    @classmethod
    def analyze(
        cls,
        df_inc_annual: pd.DataFrame,
        df_bal_annual: pd.DataFrame,
        df_cf_annual: pd.DataFrame,
        is_financial: bool = False,
    ) -> Tuple[CashConversionBridge, List[DataDiagnosticRequest]]:
        """
        Build the PAT -> CFO -> FCF cash conversion bridge from the latest annual data.
        """
        diagnostic_requests: List[DataDiagnosticRequest] = []

        if df_inc_annual.empty or df_cf_annual.empty:
            diagnostic_requests.append(
                DataDiagnosticRequest(
                    request_type="missing_data",
                    item="cash_flow_statement",
                    reason="Annual cash flow statements unavailable for cash conversion bridge.",
                    severity="medium",
                )
            )
            return cls._empty_bridge("Cash flow data unavailable."), diagnostic_requests

        latest_inc = df_inc_annual.iloc[-1]
        latest_cf = df_cf_annual.iloc[-1]
        latest_bal = df_bal_annual.iloc[-1] if not df_bal_annual.empty else pd.Series()

        # Extract P&L items
        pbt = cls._float(latest_inc.get("profit_before_tax"))
        tax = cls._float(latest_inc.get("tax_expense", 0.0)) or 0.0
        pat = (pbt - tax) if pbt is not None else None
        depr = cls._float(latest_inc.get("depreciation_and_amortisation")) or 0.0

        # Extract Cash Flow items
        cfo = cls._float(latest_cf.get("cash_flows_from_operating_activities"))
        wc_change = cls._float(latest_cf.get("adjustments_for_working_capital_change"))
        
        # Ensure capex is always captured as a positive magnitude
        capex_ppe = abs(cls._float(latest_cf.get("purchase_of_ppe")) or 0.0)
        capex_intangibles = abs(cls._float(latest_cf.get("purchase_of_intangible_assets")) or 0.0)
        capex_total = capex_ppe + capex_intangibles

        if capex_total == 0.0:
            inv_cf = cls._float(latest_cf.get("cash_flows_from_investing_activities"))
            if inv_cf and inv_cf < 0:
                capex_total = abs(inv_cf) * 0.7  # Approximation if line item not split

        fcf = (cfo - capex_total) if cfo is not None else None

        # Conversion Ratios
        cfo_pat_ratio = (cfo / pat) if (cfo is not None and pat is not None and pat > 0) else None
        fcf_pat_ratio = (fcf / pat) if (fcf is not None and pat is not None and pat > 0) else None

        capex_str = format_capex(capex_total)

        # Quality Tier & Narrative
        if cfo is None or pat is None:
            tier = "Data Incomplete"
            narrative = "Insufficient data to compute cash conversion."
        elif cfo_pat_ratio is not None and cfo_pat_ratio >= 1.0:
            if fcf_pat_ratio is not None and fcf_pat_ratio >= 0.70:
                tier = "High Cash Generation"
                narrative = (
                    f"Strong cash conversion: Operating cash flow represents {cfo_pat_ratio*100:.1f}% of net profit, "
                    f"yielding Free Cash Flow conversion of {fcf_pat_ratio*100:.1f}% after funding {capex_str} of capex."
                )
            else:
                tier = "Robust CFO / Growth Capex Reinvestment"
                narrative = (
                    f"Operating cash flow represents {cfo_pat_ratio*100:.1f}% of PAT, with capital reinvestment "
                    f"({capex_str} Capex) moderating Free Cash Flow."
                )
        elif cfo_pat_ratio is not None and cfo_pat_ratio >= 0.65:
            tier = "Moderate Cash Conversion"
            narrative = (
                f"Moderate cash conversion: Operating cash flow generated {cfo_pat_ratio*100:.1f}% of accounting profit, "
                f"with working capital adjustments accounting for {format_inr_currency(abs(wc_change or 0.0))}."
            )
        elif cfo_pat_ratio is not None and cfo_pat_ratio < 0.65:
            tier = "Working Capital Drag / Low Cash Conversion"
            narrative = (
                f"Notice: Low cash realization. Only {cfo_pat_ratio*100:.1f}% of reported PAT converted to operating cash flow, "
                f"indicating earnings are being absorbed by working capital expansion or uncollected receivables."
            )
            diagnostic_requests.append(
                DataDiagnosticRequest(
                    request_type="verification",
                    item="cfo_to_pat_conversion",
                    reason=f"Operating cash flow conversion ({cfo_pat_ratio*100:.1f}%) is significantly below accounting net profit.",
                    checks_required=["trade_receivables_growth", "inventory_turnover", "working_capital_cycle"],
                    severity="high",
                )
            )
        else:
            tier = "Negative Cash Flow Drag"
            narrative = "Operating cash flow is negative despite positive accounting profit, indicating cash burn or working capital blockage."

        bridge = CashConversionBridge(
            net_profit_pat=round(pat, 2) if pat is not None else None,
            depreciation_amortization=round(depr, 2) if depr else None,
            working_capital_change=round(wc_change, 2) if wc_change is not None else None,
            operating_cash_flow_cfo=round(cfo, 2) if cfo is not None else None,
            cfo_to_pat_ratio=round(cfo_pat_ratio, 4) if cfo_pat_ratio is not None else None,
            capital_expenditures_capex=round(capex_total, 2) if capex_total else None,
            free_cash_flow_fcf=round(fcf, 2) if fcf is not None else None,
            fcf_to_pat_ratio=round(fcf_pat_ratio, 4) if fcf_pat_ratio is not None else None,
            conversion_quality_tier=tier,
            conversion_drivers_narrative=narrative,
        )

        return bridge, diagnostic_requests

    @classmethod
    def _empty_bridge(cls, reason: str) -> CashConversionBridge:
        return CashConversionBridge(
            conversion_quality_tier="Unavailable",
            conversion_drivers_narrative=reason,
        )

    @staticmethod
    def _float(val: Any) -> Optional[float]:
        if val is None or pd.isna(val):
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None
