"""
Balance Sheet Loader

Handles database operations for balance sheet data.
"""

from backend.etl.loaders.base_loader import BaseLoader


class BalanceSheetLoader(BaseLoader):

    def save(self, symbol, statement):

        company_id = self.get_company_id(symbol)

        query = """
            INSERT INTO balance_sheet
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

                total_assets,
                current_assets,
                noncurrent_assets,

                cash_and_cash_equivalents,
                other_bank_balances,

                current_investments,
                noncurrent_investments,

                current_financial_assets,
                noncurrent_financial_assets,

                trade_receivables_current,
                trade_receivables_noncurrent,

                inventories,
                property_plant_equipment,
                capital_work_in_progress,
                intangible_assets,

                total_liabilities,
                current_liabilities,
                noncurrent_liabilities,

                trade_payables_current,
                trade_payables_noncurrent,

                current_financial_liabilities,
                noncurrent_financial_liabilities,

                borrowings_current,
                borrowings_noncurrent,

                current_tax_liabilities,
                provisions_current,
                provisions_noncurrent,

                other_current_liabilities,
                other_noncurrent_liabilities,

                total_equity,
                equity_capital,
                reserves,

                deferred_tax_assets_net,
                deferred_tax_liabilities_net
            )
            VALUES
            (
                %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s,
                %s, %s,
                %s, %s,
                %s, %s, %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s,
                %s, %s,
                %s, %s, %s,
                %s, %s,
                %s, %s, %s,
                %s, %s
            )
            ON CONFLICT (company_id, statement_basis, period_type, period_end)
            DO UPDATE SET

                period_start = EXCLUDED.period_start,
                result_date = EXCLUDED.result_date,
                fiscal_year = EXCLUDED.fiscal_year,
                fiscal_quarter = EXCLUDED.fiscal_quarter,
                period_label = EXCLUDED.period_label,

                total_assets = EXCLUDED.total_assets,
                current_assets = EXCLUDED.current_assets,
                noncurrent_assets = EXCLUDED.noncurrent_assets,

                cash_and_cash_equivalents =
                    EXCLUDED.cash_and_cash_equivalents,

                other_bank_balances =
                    EXCLUDED.other_bank_balances,

                current_investments =
                    EXCLUDED.current_investments,

                noncurrent_investments =
                    EXCLUDED.noncurrent_investments,

                current_financial_assets =
                    EXCLUDED.current_financial_assets,

                noncurrent_financial_assets =
                    EXCLUDED.noncurrent_financial_assets,

                trade_receivables_current =
                    EXCLUDED.trade_receivables_current,

                trade_receivables_noncurrent =
                    EXCLUDED.trade_receivables_noncurrent,

                inventories =
                    EXCLUDED.inventories,

                property_plant_equipment =
                    EXCLUDED.property_plant_equipment,

                capital_work_in_progress =
                    EXCLUDED.capital_work_in_progress,

                intangible_assets =
                    EXCLUDED.intangible_assets,

                total_liabilities =
                    EXCLUDED.total_liabilities,

                current_liabilities =
                    EXCLUDED.current_liabilities,

                noncurrent_liabilities =
                    EXCLUDED.noncurrent_liabilities,

                trade_payables_current =
                    EXCLUDED.trade_payables_current,

                trade_payables_noncurrent =
                    EXCLUDED.trade_payables_noncurrent,

                current_financial_liabilities =
                    EXCLUDED.current_financial_liabilities,

                noncurrent_financial_liabilities =
                    EXCLUDED.noncurrent_financial_liabilities,

                borrowings_current =
                    EXCLUDED.borrowings_current,

                borrowings_noncurrent =
                    EXCLUDED.borrowings_noncurrent,

                current_tax_liabilities =
                    EXCLUDED.current_tax_liabilities,

                provisions_current =
                    EXCLUDED.provisions_current,

                provisions_noncurrent =
                    EXCLUDED.provisions_noncurrent,

                other_current_liabilities =
                    EXCLUDED.other_current_liabilities,

                other_noncurrent_liabilities =
                    EXCLUDED.other_noncurrent_liabilities,

                total_equity =
                    EXCLUDED.total_equity,

                equity_capital =
                    EXCLUDED.equity_capital,

                reserves =
                    EXCLUDED.reserves,

                deferred_tax_assets_net =
                    EXCLUDED.deferred_tax_assets_net,

                deferred_tax_liabilities_net =
                    EXCLUDED.deferred_tax_liabilities_net,
                updated_at = CURRENT_TIMESTAMP;
        """

        params = (
            company_id,
            statement["period_start"],
            statement["period_end"],
            statement["result_date"],

            statement.get("period_type", "annual"),
            statement.get("statement_basis", "standalone"),
            statement.get("fiscal_year"),
            statement.get("fiscal_quarter"),
            statement.get("period_label"),

            statement["total_assets"],
            statement["current_assets"],
            statement["noncurrent_assets"],

            statement["cash_and_cash_equivalents"],
            statement["other_bank_balances"],

            statement["current_investments"],
            statement["noncurrent_investments"],

            statement["current_financial_assets"],
            statement["noncurrent_financial_assets"],

            statement["trade_receivables_current"],
            statement["trade_receivables_noncurrent"],

            statement["inventories"],
            statement["property_plant_equipment"],
            statement["capital_work_in_progress"],
            statement["intangible_assets"],

            statement["total_liabilities"],
            statement["current_liabilities"],
            statement["noncurrent_liabilities"],

            statement["trade_payables_current"],
            statement["trade_payables_noncurrent"],

            statement["current_financial_liabilities"],
            statement["noncurrent_financial_liabilities"],

            statement["borrowings_current"],
            statement["borrowings_noncurrent"],

            statement["current_tax_liabilities"],
            statement["provisions_current"],
            statement["provisions_noncurrent"],

            statement["other_current_liabilities"],
            statement["other_noncurrent_liabilities"],

            statement["total_equity"],
            statement["equity_capital"],
            statement["reserves"],

            statement["deferred_tax_assets_net"],
            statement["deferred_tax_liabilities_net"],
        )

        self.insert(query, params)