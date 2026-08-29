from backend.config.settings import FINEDGE_API_KEY
from backend.database.connection import get_connection

from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.prices import PriceAPI

from backend.etl.loaders.technical_loader import TechnicalLoader
from backend.etl.pipelines.technical_pipeline import TechnicalPipeline


def main():

    symbol = "TCS"

    client = FinEdgeClient(FINEDGE_API_KEY)

    price_api = PriceAPI(client)

    connection = get_connection()

    loader = TechnicalLoader(connection)

    pipeline = TechnicalPipeline(
        technical_api=price_api,
        loader=loader,
    )

    try:

        records = pipeline.load_daily_history(
            symbol=symbol,
            from_year=2024,
            to_year=2024,
        )

        print("=" * 60)
        print("FinEdge Technical Pipeline Test")
        print("=" * 60)
        print(f"Symbol          : {symbol}")
        print(f"Valid records   : {len(records)}")
        print()
        print("First record:")
        print(records[0])
        print()
        print("Last record:")
        print(records[-1])
        print()
        print("✓ Technical data loaded successfully.")

    except Exception:

        connection.rollback()
        raise

    finally:

        loader.close()
        connection.close()


if __name__ == "__main__":
    main()