from backend.config.settings import FINEDGE_API_KEY
from backend.providers.finedge.client import FinEdgeClient


def main():
    # Initialize FinEdge client with API key
    client = FinEdgeClient(FINEDGE_API_KEY)

    print("Fetching FinEdge index master...")

    response = client.get(
        endpoint="/index/master"
    )

    if not response:
        raise RuntimeError("Empty response received from FinEdge")

    # Find Nifty 500
    nifty500 = None

    for index in response:
        if index.get("index_symbol") == "NIF500":
            nifty500 = index
            break

    if nifty500 is None:
        raise RuntimeError("Nifty 500 index (NIF500) not found")

    constituents = nifty500.get("constituents") or []

    # Remove duplicates while preserving order
    symbols = list(dict.fromkeys(constituents))

    print(f"Nifty 500 symbols received: {len(symbols)}")

    print("\nFirst 20 symbols:")
    for symbol in symbols[:20]:
        print(symbol)

    print("\nLast 20 symbols:")
    for symbol in symbols[-20:]:
        print(symbol)

    # Save locally
    output_file = "data/nifty500_symbols.txt"

    with open(output_file, "w") as f:
        for symbol in symbols:
            f.write(symbol + "\n")

    print(f"\nSaved symbols to: {output_file}")


if __name__ == "__main__":
    main()