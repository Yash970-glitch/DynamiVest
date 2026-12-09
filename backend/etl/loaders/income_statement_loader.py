"""
Income Statement Loader

Handles database operations for income statement data.
"""

from backend.etl.loaders.base_loader import BaseLoader


class IncomeStatementLoader(BaseLoader):

    def save(self, symbol, statement):

        company_id = self.get_company_id(symbol)

        self.insert(
            """
            INSERT INTO income_statement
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

                revenue_from_operations,
                other_revenue_from_operations,
                other_income,
                total_income,
                total_expenses,

                cost_of_materials_consumed,
                purchases_of_stock_in_trade,
                changes_in_inventories,
                employee_benefit_expense,
                depreciation_and_amortisation,
                finance_costs,
                other_expenses,

                profit_before_tax,
                current_tax,
                deferred_tax,
                tax_expense,

                exceptional_items_before_tax,
                extraordinary_items,

                diluted_outstanding_shares,
                eps,

                other_comprehensive_income_net_of_taxes,
                non_controlling_interests
            )
            VALUES
            (
                %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s,
                %s, %s,
                %s, %s,
                %s, %s
            )
            ON CONFLICT (company_id, statement_basis, period_type, period_end)
            DO UPDATE SET
                period_start = EXCLUDED.period_start,
                result_date = EXCLUDED.result_date,
                fiscal_year = EXCLUDED.fiscal_year,
                fiscal_quarter = EXCLUDED.fiscal_quarter,
                period_label = EXCLUDED.period_label,

                revenue_from_operations =
                    EXCLUDED.revenue_from_operations,
                other_revenue_from_operations =
                    EXCLUDED.other_revenue_from_operations,
                other_income =
                    EXCLUDED.other_income,
                total_income =
                    EXCLUDED.total_income,
                total_expenses =
                    EXCLUDED.total_expenses,

                cost_of_materials_consumed =
                    EXCLUDED.cost_of_materials_consumed,
                purchases_of_stock_in_trade =
                    EXCLUDED.purchases_of_stock_in_trade,
                changes_in_inventories =
                    EXCLUDED.changes_in_inventories,
                employee_benefit_expense =
                    EXCLUDED.employee_benefit_expense,
                depreciation_and_amortisation =
                    EXCLUDED.depreciation_and_amortisation,
                finance_costs =
                    EXCLUDED.finance_costs,
                other_expenses =
                    EXCLUDED.other_expenses,

                profit_before_tax =
                    EXCLUDED.profit_before_tax,
                current_tax =
                    EXCLUDED.current_tax,
                deferred_tax =
                    EXCLUDED.deferred_tax,
                tax_expense =
                    EXCLUDED.tax_expense,

                exceptional_items_before_tax =
                    EXCLUDED.exceptional_items_before_tax,
                extraordinary_items =
                    EXCLUDED.extraordinary_items,

                diluted_outstanding_shares =
                    EXCLUDED.diluted_outstanding_shares,
                eps =
                    EXCLUDED.eps,

                other_comprehensive_income_net_of_taxes =
                    EXCLUDED.other_comprehensive_income_net_of_taxes,
                non_controlling_interests =
                    EXCLUDED.non_controlling_interests,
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

                statement["revenue_from_operations"],
                statement["other_revenue_from_operations"],
                statement["other_income"],
                statement["total_income"],
                statement["total_expenses"],

                statement["cost_of_materials_consumed"],
                statement["purchases_of_stock_in_trade"],
                statement["changes_in_inventories"],
                statement["employee_benefit_expense"],
                statement["depreciation_and_amortisation"],
                statement["finance_costs"],
                statement["other_expenses"],

                statement["profit_before_tax"],
                statement["current_tax"],
                statement["deferred_tax"],
                statement["tax_expense"],

                statement["exceptional_items_before_tax"],
                statement["extraordinary_items"],

                statement["diluted_outstanding_shares"],
                statement["eps"],

                statement["other_comprehensive_income_net_of_taxes"],
                statement["non_controlling_interests"],
            ),
        )