"""
Index Constituent Loader

Handles database operations for loading index constituents into index_constituents table.
"""

from datetime import date
from backend.etl.loaders.base_loader import BaseLoader


class IndexConstituentLoader(BaseLoader):

    def get_index_id(self, index_symbol: str) -> int:
        """Get index_id from market_indexes by index_symbol."""
        row = self.fetch_one(
            """
            SELECT index_id
            FROM market_indexes
            WHERE index_symbol = %s;
            """,
            (index_symbol,),
        )
        if row is None:
            raise ValueError(f"Index '{index_symbol}' not found in market_indexes table.")
        return row[0]

    def save_constituents(
        self,
        index_symbol: str,
        constituent_symbols: list[str],
        effective_from: date | str | None = None,
    ) -> tuple[int, int]:
        """
        Save constituent symbols for a given index.
        Returns tuple of (successful_count, skipped_count).
        """
        if effective_from is None:
            effective_from = date.today()

        index_id = self.get_index_id(index_symbol)
        successful = 0
        skipped = 0

        for symbol in constituent_symbols:
            if not symbol:
                continue

            symbol_clean = symbol.strip().upper()

            # Attempt to resolve company_id from companies table
            row = self.fetch_one(
                """
                SELECT company_id
                FROM companies
                WHERE symbol = %s OR nse_code = %s OR bse_code = %s;
                """,
                (symbol_clean, symbol_clean, symbol_clean),
            )

            if row is None:
                skipped += 1
                continue

            company_id = row[0]

            self.insert(
                """
                INSERT INTO index_constituents
                (
                    index_id,
                    company_id,
                    effective_from
                )
                VALUES
                (
                    %s, %s, %s
                )
                ON CONFLICT (index_id, company_id, effective_from)
                DO UPDATE SET
                    updated_at = CURRENT_TIMESTAMP;
                """,
                (
                    index_id,
                    company_id,
                    effective_from,
                ),
            )
            successful += 1

        return successful, skipped
