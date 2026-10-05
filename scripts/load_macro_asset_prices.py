"""
Load 5-Year Historical Daily Price Data for Macro Sentiment Assets (Gold, Crude, Copper, Silver, USD/INR)

Instruments:
1. Gold (GC=F) - Precious Metal / Safe Haven / Inflation Hedge
2. Crude Oil (CL=F) - Energy / Inflation / Current Account Deficit Pressure
3. Copper (HG=F) - Industrial Metal / Global Growth Bellwether ("Dr. Copper")
4. Silver (SI=F) - Precious & Industrial Metal
5. USD/INR (USDINR=X) - Currency / FII Inflow & Import Cost Pressure

Flow:
    market_indexes table (COMMODITY & FX entries)
        ↓
    Yahoo Finance API (YahooIndexAPI)
        ↓
    IndexPricePipeline & IndexPriceLoader
        ↓
    index_price_history table in PostgreSQL
"""

import sys
import time
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.database.connection import get_connection
from backend.etl.loaders.index_price_loader import IndexPriceLoader
from backend.etl.pipelines.index_price_pipeline import IndexPricePipeline
from backend.providers.yahoo.index import YahooIndexAPI


MACRO_INSTRUMENTS = [
    {
        "symbol": "GOLD",
        "name": "Gold Continuous Futures",
        "type": "COMMODITY",
        "sub_type": "PRECIOUS_METALS",
        "exchange": "COMEX",
        "description": "Gold Futures Continuous contract (USD/oz) via COMEX",
    },
    {
        "symbol": "CRUDEOIL",
        "name": "Crude Oil WTI Futures",
        "type": "COMMODITY",
        "sub_type": "ENERGY",
        "exchange": "NYMEX",
        "description": "Crude Oil WTI Futures Continuous contract (USD/bbl) via NYMEX",
    },
    {
        "symbol": "COPPER",
        "name": "Copper Continuous Futures",
        "type": "COMMODITY",
        "sub_type": "INDUSTRIAL_METALS",
        "exchange": "COMEX",
        "description": "High Grade Copper Futures Continuous contract (USD/lb) via COMEX",
    },
    {
        "symbol": "SILVER",
        "name": "Silver Continuous Futures",
        "type": "COMMODITY",
        "sub_type": "PRECIOUS_METALS",
        "exchange": "COMEX",
        "description": "Silver Futures Continuous contract (USD/oz) via COMEX",
    },
    {
        "symbol": "USDINR",
        "name": "USD / INR Spot Currency",
        "type": "FX",
        "sub_type": "CURRENCY",
        "exchange": "FOREX",
        "description": "US Dollar to Indian Rupee Spot Exchange Rate",
    },
]


def ensure_macro_instruments_in_db():
    """Ensure macro commodity and FX instruments are registered in market_indexes table."""
    connection = get_connection()
    cursor = connection.cursor()

    try:
        # Get Yahoo Finance provider_id or fallback to 1
        cursor.execute("SELECT provider_id FROM data_providers WHERE provider_name = 'Yahoo Finance';")
        row = cursor.fetchone()
        provider_id = row[0] if row else 1

        for inst in MACRO_INSTRUMENTS:
            cursor.execute(
                """
                INSERT INTO market_indexes (
                    provider_id, index_symbol, index_name, index_type, index_sub_type, exchange, description
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (provider_id, index_symbol) DO UPDATE SET
                    index_name = EXCLUDED.index_name,
                    index_type = EXCLUDED.index_type,
                    index_sub_type = EXCLUDED.index_sub_type,
                    exchange = EXCLUDED.exchange,
                    description = EXCLUDED.description,
                    updated_at = CURRENT_TIMESTAMP;
                """,
                (
                    provider_id,
                    inst["symbol"],
                    inst["name"],
                    inst["type"],
                    inst["sub_type"],
                    inst["exchange"],
                    inst["description"],
                ),
            )
        connection.commit()
    finally:
        cursor.close()
        connection.close()


def main():
    print("=" * 80)
    print("DYNAMIVEST - 5-YEAR MACRO ASSET PRICE INGESTION (COMMODITIES + FX)")
    print("=" * 80)
    print("Instruments         : Gold, Crude Oil, Copper, Silver, USD/INR")
    print("Historical Range    : 5 Years Daily (1d)")
    print("Provider            : Yahoo Finance (yfinance)")
    print()

    # 1. Register in market_indexes
    ensure_macro_instruments_in_db()

    yahoo_api = YahooIndexAPI()
    successful = []
    failed = []
    total_candles_loaded = 0

    print("Ingesting Price History...")
    print("-" * 80)

    for inst in MACRO_INSTRUMENTS:
        sym = inst["symbol"]
        name = inst["name"]
        ticker = yahoo_api.get_yahoo_ticker(sym)

        print(f"Loading 5-year history for {name} ({sym} → {ticker})...")

        connection = get_connection()
        loader = IndexPriceLoader(connection)

        try:
            pipeline = IndexPricePipeline(loader=loader, yahoo_index_api=yahoo_api)
            records = pipeline.run(index_symbol=sym, range_period="5y")

            successful.append({"symbol": sym, "name": name, "rows": len(records)})
            total_candles_loaded += len(records)

            print(f"    ✓ {sym:<10} ({name:<28}) → Loaded {len(records):>4} daily candles")

        except Exception as error:
            connection.rollback()
            failed.append({"symbol": sym, "name": name, "error": str(error)})
            print(f"    ✗ {sym:<10} ({name:<28}) → Failed: {error}")

        finally:
            loader.close()
            connection.close()

        time.sleep(0.5)

    print()
    print("=" * 80)
    print("MARKET ASSET PRICE LOADING COMPLETE")
    print("=" * 80)
    print(f"{'Instrument':<28} {'Status':<10} {'Rows'}")
    print("-" * 80)

    for s in successful:
        print(f"{s['name']:<28} {'SUCCESS':<10} {s['rows']}")

    for f in failed:
        print(f"{f['name']:<28} {'FAILED':<10} 0 ({f['error']})")

    print("-" * 80)
    print(f"Total instruments : {len(MACRO_INSTRUMENTS)}")
    print(f"Successful        : {len(successful)}")
    print(f"Failed            : {len(failed)}")
    print(f"Total candles     : {total_candles_loaded:,}")
    print("=" * 80)


if __name__ == "__main__":
    main()
