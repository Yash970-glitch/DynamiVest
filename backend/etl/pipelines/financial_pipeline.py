"""
Financial ETL Pipeline

Extracts, transforms, and loads:
    - Income Statement
    - Balance Sheet
    - Cash Flow Statement
"""

from backend.database.connection import get_connection

from backend.etl.extract import Extractor
from backend.etl.validate import Validator
from backend.etl.transform import Transformer

from backend.etl.loaders.income_statement_loader import (
    IncomeStatementLoader,
)
from backend.etl.loaders.balance_sheet_loader import (
    BalanceSheetLoader,
)
from backend.etl.loaders.cash_flow_loader import (
    CashFlowLoader,
)


class FinancialPipeline:

    def __init__(self, financial_api):
        self.financial_api = financial_api

    def run(self, symbol: str, period: str = "annual"):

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
                statement_type="s",
                statement_code="pl",
                period=period,
            )

            validator.validate(raw_income)

            income_statements = self._extract_records(raw_income)

            for statement in income_statements:

                transformed = transformer.transform_income_statement(
                    statement
                )

                income_loader.save(
                    symbol,
                    transformed,
                )

            # --------------------------------------------------
            # 2. Balance Sheet
            # --------------------------------------------------

            balance_extractor = Extractor(
                self.financial_api.get_financial_statements
            )

            raw_balance = balance_extractor.extract(
                symbol=symbol,
                statement_type="s",
                statement_code="bs",
                period=period,
            )

            validator.validate(raw_balance)

            balance_statements = self._extract_records(raw_balance)

            for statement in balance_statements:

                transformed = transformer.transform_balance_sheet(
                    statement
                )

                balance_loader.save(
                    symbol,
                    transformed,
                )

            # --------------------------------------------------
            # 3. Cash Flow Statement
            # --------------------------------------------------

            cashflow_extractor = Extractor(
                self.financial_api.get_financial_statements
            )

            raw_cashflow = cashflow_extractor.extract(
                symbol=symbol,
                statement_type="s",
                statement_code="cf",
                period=period,
            )

            validator.validate(raw_cashflow)

            cashflow_statements = self._extract_records(raw_cashflow)

            for statement in cashflow_statements:

                transformed = transformer.transform_cash_flow(
                    statement
                )

                cashflow_loader.save(
                    symbol,
                    transformed,
                )

            # --------------------------------------------------
            # Commit everything together
            # --------------------------------------------------

            connection.commit()

            print(
                f"✅ Financial data loaded successfully: {symbol}"
            )

        except Exception:

            connection.rollback()
            raise

        finally:

            income_loader.close()
            balance_loader.close()
            cashflow_loader.close()

            connection.close()

    @staticmethod
    def _extract_records(data):
        """
        Normalize the FinEdge response into a list of
        individual statement records.

        Handles the common cases where the API returns either:
            - a list directly
            - a dictionary containing a list
            - a single statement dictionary
        """

        if isinstance(data, list):
            return data

        if isinstance(data, dict):

            # Common container keys
            for key in (
                "data",
                "results",
                "statements",
                "financials",
            ):

                value = data.get(key)

                if isinstance(value, list):
                    return value

                if isinstance(value, dict):
                    return [value]

            # Single statement response
            return [data]

        raise TypeError(
            f"Unexpected financial response type: "
            f"{type(data).__name__}"
        )
        

        