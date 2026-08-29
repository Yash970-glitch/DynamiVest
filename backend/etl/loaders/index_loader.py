"""
Market Index Loader

Loads index master data into market_indexes.
"""

from backend.etl.loaders.base_loader import BaseLoader


class IndexLoader(BaseLoader):

    def save(self, index):

        provider_id = self.get_provider_id("FinEdge")

        self.insert(
            """
            INSERT INTO market_indexes
            (
                provider_id,
                index_symbol,
                index_name,
                index_type,
                index_sub_type,
                exchange,
                description
            )
            VALUES
            (
                %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (provider_id, index_symbol)
            DO UPDATE SET
                index_name = EXCLUDED.index_name,
                index_type = EXCLUDED.index_type,
                index_sub_type = EXCLUDED.index_sub_type,
                exchange = EXCLUDED.exchange,
                description = EXCLUDED.description,
                updated_at = CURRENT_TIMESTAMP;
            """,
            (
                provider_id,
                index["index_symbol"],
                index["index_name"],
                index.get("index_type"),
                index.get("index_sub_type"),
                index.get("exchange"),
                index.get("description"),
            ),
        )