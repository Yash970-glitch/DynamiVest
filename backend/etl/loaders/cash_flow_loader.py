"""
Cash Flow Loader

Handles database operations for cash flow data.
"""

from backend.etl.loaders.base_loader import BaseLoader


class CashFlowLoader(BaseLoader):

    def save(self, symbol, statement):

        company_id = self.get_company_id(symbol)

        self.insert(
            """
            INSERT INTO cash_flow_statement
            (
                company_id,
                period_start,
                period_end,
                result_date,

                period_type,
                statement_basis,
                fiscal_year,
                fiscal_quarter,
                period_label,

                cash_flows_from_operating_activities,
                adjustments_for_working_capital_change,
                income_taxes_paid_operating,
                interest_paid_operating,
                interest_received_operating,

                cash_flows_from_investing_activities,
                purchase_of_ppe,
                purchase_of_intangible_assets,
                purchase_of_fixed_intangible_assets,
                sale_of_fixed_intangible_assets,
                dividends_received_investing,
                interest_received_investing,
                obtaining_control_of_subsidiaries,
                losing_control_of_subsidiaries,
                other_investing_cash_flows,

                cash_flows_from_financing_activities,
                dividends_paid_financing,
                repayments_of_borrowings,
                proceeds_from_borrowings,

                foreign_exchange_effects,
                net_cash_flow
            )
            VALUES
            (
                %s, %s, %s, %s,
                %s, %s, %s, %s, %s,

                %s, %s, %s, %s, %s,

                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,

                %s, %s, %s, %s,

                %s, %s
            )
            ON CONFLICT (company_id, statement_basis, period_type, period_end)
            DO UPDATE SET
                period_start = EXCLUDED.period_start,
                result_date = EXCLUDED.result_date,
                fiscal_year = EXCLUDED.fiscal_year,
                fiscal_quarter = EXCLUDED.fiscal_quarter,
                period_label = EXCLUDED.period_label,

                cash_flows_from_operating_activities =
                    EXCLUDED.cash_flows_from_operating_activities,
                adjustments_for_working_capital_change =
                    EXCLUDED.adjustments_for_working_capital_change,
                income_taxes_paid_operating =
                    EXCLUDED.income_taxes_paid_operating,
                interest_paid_operating =
                    EXCLUDED.interest_paid_operating,
                interest_received_operating =
                    EXCLUDED.interest_received_operating,

                cash_flows_from_investing_activities =
                    EXCLUDED.cash_flows_from_investing_activities,
                purchase_of_ppe =
                    EXCLUDED.purchase_of_ppe,
                purchase_of_intangible_assets =
                    EXCLUDED.purchase_of_intangible_assets,
                purchase_of_fixed_intangible_assets =
                    EXCLUDED.purchase_of_fixed_intangible_assets,
                sale_of_fixed_intangible_assets =
                    EXCLUDED.sale_of_fixed_intangible_assets,
                dividends_received_investing =
                    EXCLUDED.dividends_received_investing,
                interest_received_investing =
                    EXCLUDED.interest_received_investing,
                obtaining_control_of_subsidiaries =
                    EXCLUDED.obtaining_control_of_subsidiaries,
                losing_control_of_subsidiaries =
                    EXCLUDED.losing_control_of_subsidiaries,
                other_investing_cash_flows =
                    EXCLUDED.other_investing_cash_flows,

                cash_flows_from_financing_activities =
                    EXCLUDED.cash_flows_from_financing_activities,
                dividends_paid_financing =
                    EXCLUDED.dividends_paid_financing,
                repayments_of_borrowings =
                    EXCLUDED.repayments_of_borrowings,
                proceeds_from_borrowings =
                    EXCLUDED.proceeds_from_borrowings,

                foreign_exchange_effects =
                    EXCLUDED.foreign_exchange_effects,
                net_cash_flow =
                    EXCLUDED.net_cash_flow,
                updated_at = CURRENT_TIMESTAMP;
            """,
            (
                company_id,
                statement["period_start"],
                statement["period_end"],
                statement["result_date"],

                statement.get("period_type", "annual"),
                statement.get("statement_basis", "standalone"),
                statement.get("fiscal_year"),
                statement.get("fiscal_quarter"),
                statement.get("period_label"),

                statement["cash_flows_from_operating_activities"],
                statement["adjustments_for_working_capital_change"],
                statement["income_taxes_paid_operating"],
                statement["interest_paid_operating"],
                statement["interest_received_operating"],

                statement["cash_flows_from_investing_activities"],
                statement["purchase_of_ppe"],
                statement["purchase_of_intangible_assets"],
                statement["purchase_of_fixed_intangible_assets"],
                statement["sale_of_fixed_intangible_assets"],
                statement["dividends_received_investing"],
                statement["interest_received_investing"],
                statement["obtaining_control_of_subsidiaries"],
                statement["losing_control_of_subsidiaries"],
                statement["other_investing_cash_flows"],

                statement["cash_flows_from_financing_activities"],
                statement["dividends_paid_financing"],
                statement["repayments_of_borrowings"],
                statement["proceeds_from_borrowings"],

                statement["foreign_exchange_effects"],
                statement["net_cash_flow"],
            ),
        )