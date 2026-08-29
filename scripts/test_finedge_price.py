from backend.config.settings import FINEDGE_API_KEY
from backend.providers.finedge.client import FinEdgeClient
from backend.providers.finedge.prices import PriceAPI


def main():

    client = FinEdgeClient(FINEDGE_API_KEY)

    price_api = PriceAPI(client)

    data = price_api.get_historical_adjusted_price(
        symbol="TCS",
        from_year=2024,
        to_year=2024,
    )

    print("=" * 60)
    print("FinEdge Historical Adjusted Price Test")
    print("=" * 60)

    print(type(data))
    print(data)


if __name__ == "__main__":
    main()