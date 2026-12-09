"""
Financial ETL Pipeline

Extracts, transforms, and loads:
    - Income Statement
    - Balance Sheet
    - Cash Flow Statement

Supports both:
    - Annual statements (period="annual")
    - Quarterly statements (period="quarterly")
"""

from backend.database.connection import get_connection
from backend.etl.extract import Extractor
from backend.etl.validate import Validator
from backend.etl.transform import Transformer

from backend.etl.loaders.income_statement_loader import IncomeStatementLoader
from backend.etl.loaders.balance_sheet_loader import BalanceSheetLoader
from backend.etl.loaders.cash_flow_loader import CashFlowLoader


STATEMENT_TYPES = {
    "standalone": "s",
    "consolidated": "c",
}


class FinancialPipeline:

    def __init__(self, financial_api):
        self.financial_api = financial_api

    def run(
        self,
        symbol: str,
        period: str = "annual",
        min_year: int = 2021,
        max_year: int = 2026,
        basis: str = "standalone",
    ):

        # FinEdge statement_type: "s" = standalone, "c" = consolidated
        statement_type = STATEMENT_TYPES[basis]

        connection = get_connection()

        income_loader = IncomeStatementLoader(connection)
        balance_loader = BalanceSheetLoader(connection)
        cashflow_loader = CashFlowLoader(connection)

        try:
            transformer = Transformer()
            validator = Validator()

            # --------------------------------------------------
            # 1. Income Statement
            # --------------------------------------------------
            income_extractor = Extractor(
                self.financial_api.get_financial_statements
            )

            raw_income = income_extractor.extract(
                symbol=symbol,
                statement_type=statement_type,
                statement_code="pl",
                period=period,
            )

            validator.validate(raw_income)
            income_statements = self._extract_records(raw_income)

            income_loaded = 0
            for statement in income_statements:
                if not self._is_within_year_range(statement, min_year, max_year):
                    continue

                transformed = transformer.transform_income_statement(
                    statement,
                    period_type=period,
                )
                transformed["statement_basis"] = basis

                income_loader.save(
                    symbol,
                    transformed,
                )
                income_loaded += 1

            # --------------------------------------------------
            # 2. Balance Sheet
            # --------------------------------------------------
            balance_extractor = Extractor(
                self.financial_api.get_financial_statements
            )

            raw_balance = balance_extractor.extract(
                symbol=symbol,
                statement_type=statement_type,
                statement_code="bs",
                period=period,
            )

            validator.validate(raw_balance)
            balance_statements = self._extract_records(raw_balance)

            balance_loaded = 0
            for statement in balance_statements:
                if not self._is_within_year_range(statement, min_year, max_year):
                    continue

                transformed = transformer.transform_balance_sheet(
                    statement,
                    period_type=period,
                )
                transformed["statement_basis"] = basis

                balance_loader.save(
                    symbol,
                    transformed,
                )
                balance_loaded += 1

            # --------------------------------------------------
            # 3. Cash Flow Statement
            # --------------------------------------------------
            cashflow_extractor = Extractor(
                self.financial_api.get_financial_statements
            )

            raw_cashflow = cashflow_extractor.extract(
                symbol=symbol,
                statement_type=statement_type,
                statement_code="cf",
                period=period,
            )

            validator.validate(raw_cashflow)
            cashflow_statements = self._extract_records(raw_cashflow)

            cashflow_loaded = 0
            for statement in cashflow_statements:
                if not self._is_within_year_range(statement, min_year, max_year):
                    continue

                transformed = transformer.transform_cash_flow(
                    statement,
                    period_type=period,
                )
                transformed["statement_basis"] = basis

                cashflow_loader.save(
                    symbol,
                    transformed,
                )
                cashflow_loaded += 1

            # --------------------------------------------------
            # Commit everything together
            # --------------------------------------------------
            connection.commit()

            return {
                "income_statements": income_loaded,
                "balance_sheets": balance_loaded,
                "cash_flows": cashflow_loaded,
            }

        except Exception:
            connection.rollback()
            raise

        finally:
            income_loader.close()
            balance_loader.close()
            cashflow_loader.close()
            connection.close()

    @staticmethod
    def _is_within_year_range(statement: dict, min_year: int, max_year: int) -> bool:
        """Filter statement records within the target historical year range."""
        p_end = statement.get("period_end") or statement.get("period_start")
        if not p_end:
            return True

        p_str = str(p_end).strip()
        if len(p_str) >= 4 and p_str[:4].isdigit():
            yr = int(p_str[:4])
            return min_year <= yr <= max_year

        return True

    @staticmethod
    def _extract_records(data):
        """
        Normalize the FinEdge response into a list of
        individual statement records.
        """
        if isinstance(data, list):
            return data

        if isinstance(data, dict):
            for key in (
                "financials",
                "data",
                "results",
                "statements",
            ):
                value = data.get(key)
                if isinstance(value, list):
                    return value
                if isinstance(value, dict):
                    return [value]

            return [data]

        raise TypeError(
            f"Unexpected financial response type: {type(data).__name__}"
        )