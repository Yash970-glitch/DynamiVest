"""
Seed Script for Data Providers

Purpose:
    Populate the data_providers master table with
    the providers used by DynamiVest.

Run:
    python -m backend.database.seeds.seed_data_providers
"""

from backend.database.connection import get_connection


PROVIDERS = [
    {
        "provider_name": "FinEdge",
        "provider_type": "API",
        "website": "https://www.finedgeapi.com",
        "description": "Primary market data provider for DynamiVest",
    },
    {
        "provider_name": "Yahoo Finance",
        "provider_type": "Market Data",
        "website": "https://finance.yahoo.com",
        "description": "Secondary market data and index price provider",
    },
]


def seed_data_providers():

    conn = get_connection()
    cursor = conn.cursor()

    try:

        for provider in PROVIDERS:

            cursor.execute(
                """
                INSERT INTO data_providers
                (
                    provider_name,
                    provider_type,
                    website,
                    description
                )
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (provider_name)
                DO NOTHING;
                """,
                (
                    provider["provider_name"],
                    provider["provider_type"],
                    provider["website"],
                    provider["description"],
                ),
            )

        conn.commit()

        print("✅ Data providers seeded successfully.")

    except Exception as e:

        conn.rollback()
        print(f"❌ Error: {e}")

    finally:

        cursor.close()
        conn.close()


if __name__ == "__main__":
    seed_data_providers()