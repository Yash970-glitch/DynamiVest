from backend.providers.yahoo.client import YahooClient
from backend.providers.yahoo.technical import TechnicalAPI

from backend.etl.loaders.technical_loader import TechnicalLoader
from backend.etl.pipelines.technical_pipeline import TechnicalPipeline


def main():

    client = YahooClient()

    technical_api = TechnicalAPI(client)

    loader = TechnicalLoader()

    pipeline = TechnicalPipeline(
        technical_api=technical_api,
        loader=loader,
    )

    print("Loading Daily Data...")
    pipeline.load_daily_history("ITC")

    print("Loading 4 Hour Data...")
    pipeline.load_4h_history("ITC")

    loader.close()

    print("Technical Pipeline Completed Successfully!")


if __name__ == "__main__":
    main()
