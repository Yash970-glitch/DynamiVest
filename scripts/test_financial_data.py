from backend.config.settings import FINEDGE_API_KEY
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.financials import FinancialAPI


def main():

    client = FinEdgeClient(FINEDGE_API_KEY)

    financial_api = FinancialAPI(client)

    data = financial_api.get_financial_statements(
        symbol="TCS",
        statement_type="s",
        statement_code="bs",
        period="annual",
    )

    print(data)


if __name__ == "__main__":
    main()