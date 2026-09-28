"""
Fundamental Feature Loader

Handles batch insertion, upserting, and duplicate prevention of precomputed fundamental
features into the fundamental_features PostgreSQL table.
"""

from typing import List, Tuple
import pandas as pd
from psycopg2.extras import execute_batch
from backend.etl.loaders.base_loader import BaseLoader


class FundamentalFeatureLoader(BaseLoader):
    """
    Database loader for precomputed fundamental features.
    Provides flexible duplicate handling:
      - 'upsert': Updates existing records on re-computation.
      - 'skip': Ignores existing records (DO NOTHING) on duplicate conflict.
    Note: Does NOT commit internally; transaction ownership belongs to calling pipeline/script.
    """

    def fetch_financial_statements(self, company_id: int) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        """
        Fetch all historical P&L, Balance Sheet, and Cash Flow statements for a company.
        """
        # 1. Income Statement
        self.cursor.execute(
            """
            SELECT
                income_statement_id, company_id, period_start, period_end, result_date,
                period_type, fiscal_year, fiscal_quarter, period_label,
                revenue_from_operations, other_revenue_from_operations, other_income,
                total_income, total_expenses,
                cost_of_materials_consumed, purchases_of_stock_in_trade, changes_in_inventories,
                employee_benefit_expense, depreciation_and_amortisation, finance_costs, other_expenses,
                profit_before_tax, current_tax, deferred_tax, tax_expense,
                exceptional_items_before_tax, extraordinary_items,
                diluted_outstanding_shares, eps
            FROM income_statement
            WHERE company_id = %s
            ORDER BY period_end ASC;
            """,
            (company_id,),
        )
        cols_inc = [desc[0] for desc in self.cursor.description]
        rows_inc = self.cursor.fetchall()
        df_inc = pd.DataFrame(rows_inc, columns=cols_inc) if rows_inc else pd.DataFrame()

        # 2. Balance Sheet
        self.cursor.execute(
            """
            SELECT
                balance_sheet_id, company_id, period_start, period_end, result_date,
                period_type, fiscal_year, fiscal_quarter, period_label,
                total_assets, current_assets, noncurrent_assets,
                cash_and_cash_equivalents, other_bank_balances,
                current_investments, noncurrent_investments,
                trade_receivables_current, trade_receivables_noncurrent,
                inventories, property_plant_equipment, capital_work_in_progress, intangible_assets,
                total_liabilities, current_liabilities, noncurrent_liabilities,
                trade_payables_current, trade_payables_noncurrent,
                borrowings_current, borrowings_noncurrent,
                total_equity, equity_capital, reserves
            FROM balance_sheet
            WHERE company_id = %s
            ORDER BY period_end ASC;
            """,
            (company_id,),
        )
        cols_bal = [desc[0] for desc in self.cursor.description]
        rows_bal = self.cursor.fetchall()
        df_bal = pd.DataFrame(rows_bal, columns=cols_bal) if rows_bal else pd.DataFrame()

        # 3. Cash Flow Statement
        self.cursor.execute(
            """
            SELECT
                cash_flow_id, company_id, period_start, period_end, result_date,
                period_type, fiscal_year, fiscal_quarter, period_label,
                cash_flows_from_operating_activities,
                adjustments_for_working_capital_change, income_taxes_paid_operating,
                interest_paid_operating, interest_received_operating,
                cash_flows_from_investing_activities,
                purchase_of_ppe, purchase_of_intangible_assets, purchase_of_fixed_intangible_assets,
                sale_of_fixed_intangible_assets,
                cash_flows_from_financing_activities,
                dividends_paid_financing, repayments_of_borrowings, proceeds_from_borrowings,
                net_cash_flow
            FROM cash_flow_statement
            WHERE company_id = %s
            ORDER BY period_end ASC;
            """,
            (company_id,),
        )
        cols_cf = [desc[0] for desc in self.cursor.description]
        rows_cf = self.cursor.fetchall()
        df_cf = pd.DataFrame(rows_cf, columns=cols_cf) if rows_cf else pd.DataFrame()

        return df_inc, df_bal, df_cf

    def get_feature_count(self, company_id: int) -> int:
        """Return total number of precomputed fundamental feature rows for company."""
        self.cursor.execute("SELECT COUNT(*) FROM fundamental_features WHERE company_id = %s;", (company_id,))
        row = self.cursor.fetchone()
        return row[0] if row else 0

    def save_features(
        self,
        company_id: int,
        features_df: pd.DataFrame,
        mode: str = "upsert"
    ) -> int:
        """
        Save calculated fundamental features DataFrame into fundamental_features table.
        """
        if features_df.empty:
            return 0

        if mode == "skip":
            conflict_clause = "ON CONFLICT (company_id, period_type, period_end_date) DO NOTHING;"
        else:  # 'upsert'
            conflict_clause = """
                ON CONFLICT (company_id, period_type, period_end_date)
                DO UPDATE SET
                    fiscal_year = EXCLUDED.fiscal_year,
                    fiscal_quarter = EXCLUDED.fiscal_quarter,
                    period_start_date = EXCLUDED.period_start_date,
                    result_date = EXCLUDED.result_date,

                    revenue_qoq_growth = EXCLUDED.revenue_qoq_growth,
                    revenue_yoy_growth = EXCLUDED.revenue_yoy_growth,
                    revenue_ttm_growth = EXCLUDED.revenue_ttm_growth,
                    ebitda_qoq_growth = EXCLUDED.ebitda_qoq_growth,
                    ebitda_yoy_growth = EXCLUDED.ebitda_yoy_growth,
                    ebitda_ttm_growth = EXCLUDED.ebitda_ttm_growth,
                    ebit_qoq_growth = EXCLUDED.ebit_qoq_growth,
                    ebit_yoy_growth = EXCLUDED.ebit_yoy_growth,
                    ebit_ttm_growth = EXCLUDED.ebit_ttm_growth,
                    pat_qoq_growth = EXCLUDED.pat_qoq_growth,
                    pat_yoy_growth = EXCLUDED.pat_yoy_growth,
                    pat_ttm_growth = EXCLUDED.pat_ttm_growth,
                    eps_qoq_growth = EXCLUDED.eps_qoq_growth,
                    eps_yoy_growth = EXCLUDED.eps_yoy_growth,
                    eps_ttm_growth = EXCLUDED.eps_ttm_growth,

                    gross_margin = EXCLUDED.gross_margin,
                    ebitda_margin = EXCLUDED.ebitda_margin,
                    ebit_margin = EXCLUDED.ebit_margin,
                    pat_margin = EXCLUDED.pat_margin,
                    roe = EXCLUDED.roe,
                    roce = EXCLUDED.roce,
                    roa = EXCLUDED.roa,

                    debt_to_equity = EXCLUDED.debt_to_equity,
                    net_debt_to_ebitda = EXCLUDED.net_debt_to_ebitda,
                    interest_coverage = EXCLUDED.interest_coverage,
                    current_ratio = EXCLUDED.current_ratio,
                    cash_to_debt = EXCLUDED.cash_to_debt,

                    cfo_to_pat = EXCLUDED.cfo_to_pat,
                    fcf = EXCLUDED.fcf,
                    fcf_to_pat = EXCLUDED.fcf_to_pat,
                    cfo_margin = EXCLUDED.cfo_margin,
                    cfo_yoy_growth = EXCLUDED.cfo_yoy_growth,
                    fcf_yoy_growth = EXCLUDED.fcf_yoy_growth,

                    asset_turnover = EXCLUDED.asset_turnover,
                    receivable_days = EXCLUDED.receivable_days,
                    inventory_days = EXCLUDED.inventory_days,
                    payable_days = EXCLUDED.payable_days,

                    calculation_version = EXCLUDED.calculation_version,
                    updated_at = CURRENT_TIMESTAMP;
            """

        insert_sql = f"""
            INSERT INTO fundamental_features (
                company_id, period_type, fiscal_year, fiscal_quarter,
                period_start_date, period_end_date, result_date,

                revenue_qoq_growth, revenue_yoy_growth, revenue_ttm_growth,
                ebitda_qoq_growth, ebitda_yoy_growth, ebitda_ttm_growth,
                ebit_qoq_growth, ebit_yoy_growth, ebit_ttm_growth,
                pat_qoq_growth, pat_yoy_growth, pat_ttm_growth,
                eps_qoq_growth, eps_yoy_growth, eps_ttm_growth,

                gross_margin, ebitda_margin, ebit_margin, pat_margin,
                roe, roce, roa,

                debt_to_equity, net_debt_to_ebitda, interest_coverage,
                current_ratio, cash_to_debt,

                cfo_to_pat, fcf, fcf_to_pat, cfo_margin,
                cfo_yoy_growth, fcf_yoy_growth,

                asset_turnover, receivable_days, inventory_days, payable_days,

                calculation_version
            ) VALUES (
                %s, %s, %s, %s,
                %s, %s, %s,

                %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s,

                %s, %s, %s, %s,
                %s, %s, %s,

                %s, %s, %s,
                %s, %s,

                %s, %s, %s, %s,
                %s, %s,

                %s, %s, %s, %s,

                %s
            )
            {conflict_clause}
        """

        records: List[Tuple] = []
        for _, row in features_df.iterrows():
            def val(col: str):
                v = row.get(col)
                if pd.isna(v) or v is None:
                    return None
                return float(v)

            records.append((
                company_id,
                row["period_type"],
                int(row["fiscal_year"]) if pd.notna(row.get("fiscal_year")) and row.get("fiscal_year") is not None else None,
                row.get("fiscal_quarter"),
                row.get("period_start_date"),
                row["period_end_date"],
                row.get("result_date"),

                val("revenue_qoq_growth"),
                val("revenue_yoy_growth"),
                val("revenue_ttm_growth"),
                val("ebitda_qoq_growth"),
                val("ebitda_yoy_growth"),
                val("ebitda_ttm_growth"),
                val("ebit_qoq_growth"),
                val("ebit_yoy_growth"),
                val("ebit_ttm_growth"),
                val("pat_qoq_growth"),
                val("pat_yoy_growth"),
                val("pat_ttm_growth"),
                val("eps_qoq_growth"),
                val("eps_yoy_growth"),
                val("eps_ttm_growth"),

                val("gross_margin"),
                val("ebitda_margin"),
                val("ebit_margin"),
                val("pat_margin"),
                val("roe"),
                val("roce"),
                val("roa"),

                val("debt_to_equity"),
                val("net_debt_to_ebitda"),
                val("interest_coverage"),
                val("current_ratio"),
                val("cash_to_debt"),

                val("cfo_to_pat"),
                val("fcf"),
                val("fcf_to_pat"),
                val("cfo_margin"),
                val("cfo_yoy_growth"),
                val("fcf_yoy_growth"),

                val("asset_turnover"),
                val("receivable_days"),
                val("inventory_days"),
                val("payable_days"),

                str(row.get("calculation_version", "v1")),
            ))

        execute_batch(self.cursor, insert_sql, records, page_size=1000)
        return len(records)
