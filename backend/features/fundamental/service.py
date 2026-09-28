"""
Fundamental Feature Service

Provides query APIs and qualitative fundamental health assessments for the
Fundamental Analysis Agent, Risk Agent, Portfolio Agent, and LLM Reasoning Agents.
"""

from typing import Any, Dict, List, Optional
from backend.database.connection import get_connection


class FundamentalFeatureService:

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()

    def get_latest_fundamentals(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve the latest precomputed quarterly and annual fundamental features for a company.
        """
        cursor = self.connection.cursor()
        try:
            # 1. Latest Quarterly Features
            cursor.execute(
                """
                SELECT
                    c.company_id, c.symbol, c.company_name,
                    ff.period_type, ff.fiscal_year, ff.fiscal_quarter,
                    ff.period_start_date, ff.period_end_date, ff.result_date,

                    ff.revenue_qoq_growth, ff.revenue_yoy_growth, ff.revenue_ttm_growth,
                    ff.ebitda_qoq_growth, ff.ebitda_yoy_growth, ff.ebitda_ttm_growth,
                    ff.ebit_qoq_growth, ff.ebit_yoy_growth, ff.ebit_ttm_growth,
                    ff.pat_qoq_growth, ff.pat_yoy_growth, ff.pat_ttm_growth,
                    ff.eps_qoq_growth, ff.eps_yoy_growth, ff.eps_ttm_growth,

                    ff.gross_margin, ff.ebitda_margin, ff.ebit_margin, ff.pat_margin,
                    ff.roe, ff.roce, ff.roa,

                    ff.debt_to_equity, ff.net_debt_to_ebitda, ff.interest_coverage,
                    ff.current_ratio, ff.cash_to_debt,

                    ff.cfo_to_pat, ff.fcf, ff.fcf_to_pat, ff.cfo_margin,
                    ff.cfo_yoy_growth, ff.fcf_yoy_growth,

                    ff.asset_turnover, ff.receivable_days, ff.inventory_days, ff.payable_days,
                    ff.calculation_version
                FROM fundamental_features ff
                JOIN companies c ON ff.company_id = c.company_id
                WHERE c.symbol = %s AND ff.period_type = 'quarterly'
                ORDER BY ff.period_end_date DESC
                LIMIT 1;
                """,
                (symbol.strip().upper(),),
            )
            cols = [desc[0] for desc in cursor.description]
            row_q = cursor.fetchone()

            # 2. Latest Annual Features
            cursor.execute(
                """
                SELECT
                    c.company_id, c.symbol, c.company_name,
                    ff.period_type, ff.fiscal_year, ff.fiscal_quarter,
                    ff.period_start_date, ff.period_end_date, ff.result_date,

                    ff.revenue_qoq_growth, ff.revenue_yoy_growth, ff.revenue_ttm_growth,
                    ff.ebitda_qoq_growth, ff.ebitda_yoy_growth, ff.ebitda_ttm_growth,
                    ff.ebit_qoq_growth, ff.ebit_yoy_growth, ff.ebit_ttm_growth,
                    ff.pat_qoq_growth, ff.pat_yoy_growth, ff.pat_ttm_growth,
                    ff.eps_qoq_growth, ff.eps_yoy_growth, ff.eps_ttm_growth,

                    ff.gross_margin, ff.ebitda_margin, ff.ebit_margin, ff.pat_margin,
                    ff.roe, ff.roce, ff.roa,

                    ff.debt_to_equity, ff.net_debt_to_ebitda, ff.interest_coverage,
                    ff.current_ratio, ff.cash_to_debt,

                    ff.cfo_to_pat, ff.fcf, ff.fcf_to_pat, ff.cfo_margin,
                    ff.cfo_yoy_growth, ff.fcf_yoy_growth,

                    ff.asset_turnover, ff.receivable_days, ff.inventory_days, ff.payable_days,
                    ff.calculation_version
                FROM fundamental_features ff
                JOIN companies c ON ff.company_id = c.company_id
                WHERE c.symbol = %s AND ff.period_type = 'annual'
                ORDER BY ff.period_end_date DESC
                LIMIT 1;
                """,
                (symbol.strip().upper(),),
            )
            row_a = cursor.fetchone()

            if not row_q and not row_a:
                return None

            dict_q = dict(zip(cols, row_q)) if row_q else {}
            dict_a = dict(zip(cols, row_a)) if row_a else {}

            sym = (dict_q or dict_a).get("symbol")
            name = (dict_q or dict_a).get("company_name")

            return {
                "symbol": sym,
                "company_name": name,
                "latest_quarter": dict_q,
                "latest_annual": dict_a,
            }

        finally:
            cursor.close()

    def close(self):
        if not self._external_conn and self.connection:
            self.connection.close()
