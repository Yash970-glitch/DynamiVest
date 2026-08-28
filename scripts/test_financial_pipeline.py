from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.financials import FinancialAPI
from backend.config.settings import FINEDGE_API_KEY

from backend.etl.pipelines.financial_pipeline import FinancialPipeline


def main():

    # API client
    client = FinEdgeClient(
        api_key=FINEDGE_API_KEY
    )

    # Financial API
    financial_api = FinancialAPI(client)

    # Pipeline
    pipeline = FinancialPipeline(financial_api)

    # Single-company test
    pipeline.run(
        symbol="TCS",
        period="annual",
    )


if __name__ == "__main__":
    main()