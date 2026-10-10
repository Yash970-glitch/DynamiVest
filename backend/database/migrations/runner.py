"""
Automated Database Migration Runner

Tracks and executes SQL migrations in explicit dependency order.
Maintains a schema_migrations table in PostgreSQL to ensure idempotent executions.
"""

from pathlib import Path
from backend.database.connection import get_connection

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# Explicit dependency order for schema baseline files
BASELINE_MANIFEST = [
    ("backend/database/schema/004_create_data_providers.sql", "data_providers"),
    ("backend/database/schema/002_create_sectors.sql", "sectors"),
    ("backend/database/schema/003_create_industries.sql", "industries"),
    ("backend/database/schema/001_create_companies.sql", "companies"),
    ("backend/database/schema/005_create_price_history.sql", "price_history"),
]

# Map migration filenames to primary tables for safe baselining on existing databases
MIGRATION_TABLE_MAP = {
    "001_create_financial_statements.sql": "income_statement",
    "002_create_market_indexes.sql": "market_indexes",
    "003_add_period_labeling_to_financials.sql": "income_statement",
    "004_create_technical_features.sql": "technical_features",
    "005_create_fundamental_features.sql": "fundamental_features",
    "006_create_market_features.sql": "market_index_features",
    "007_extend_fundamental_features.sql": "fundamental_features",
    "008_technical_forecast_evaluations.sql": "technical_forecast_evaluations",
    "009_create_news_intelligence_tables.sql": "news_articles",
    "010_create_risk_free_rates_table.sql": "risk_free_rates",
    "011_create_agent_evidence_store.sql": "agent_analyses",
    "012_create_orchestration_runs.sql": "orchestration_runs",
}


class MigrationRunner:

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()

    def _ensure_tracking_table(self):
        """Create schema_migrations tracking table if it does not exist."""
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    migration_name VARCHAR(255) PRIMARY KEY,
                    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            self.connection.commit()
        finally:
            cursor.close()

    def _is_table_exists(self, table_name: str) -> bool:
        """Check if table exists in current database schema."""
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = %s;
                """,
                (table_name,),
            )
            return cursor.fetchone() is not None
        finally:
            cursor.close()

    def _is_applied(self, rel_path: str) -> bool:
        """Check if migration path has been recorded in schema_migrations."""
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                "SELECT 1 FROM schema_migrations WHERE migration_name = %s;",
                (rel_path,),
            )
            return cursor.fetchone() is not None
        finally:
            cursor.close()

    def _record_applied(self, rel_path: str):
        """Record migration relative path in schema_migrations."""
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                INSERT INTO schema_migrations (migration_name)
                VALUES (%s)
                ON CONFLICT (migration_name) DO NOTHING;
                """,
                (rel_path,),
            )
            self.connection.commit()
        finally:
            cursor.close()

    def _apply_file(self, file_path: Path, rel_path: str):
        """Read and execute SQL file content."""
        sql_content = file_path.read_text(encoding="utf-8")
        cursor = self.connection.cursor()
        try:
            cursor.execute(sql_content)
            self.connection.commit()
            self._record_applied(rel_path)
        except Exception:
            self.connection.rollback()
            raise
        finally:
            cursor.close()

    def run_all(self) -> tuple[int, int]:
        """
        Execute baseline manifest and pending migrations.
        Returns tuple of (applied_count, skipped_count).
        """
        self._ensure_tracking_table()

        applied_cnt = 0
        skipped_cnt = 0

        # 1. Process explicit baseline manifest
        for rel_str, primary_table in BASELINE_MANIFEST:
            file_path = PROJECT_ROOT / rel_str
            if not file_path.exists():
                print(f"⚠️ Baseline file not found: {rel_str}")
                continue

            if self._is_applied(rel_str):
                skipped_cnt += 1
                continue

            # If table already exists in DB, baseline it safely
            if self._is_table_exists(primary_table):
                print(f"Baselining existing table '{primary_table}': {rel_str}")
                self._record_applied(rel_str)
                skipped_cnt += 1
                continue

            # Execute SQL script
            print(f"Applying baseline: {rel_str}")
            self._apply_file(file_path, rel_str)
            applied_cnt += 1

        # 2. Process future migrations in backend/database/migrations/*.sql
        migrations_dir = PROJECT_ROOT / "backend/database/migrations"
        if migrations_dir.exists():
            migration_files = sorted(migrations_dir.glob("*.sql"))
            for file_path in migration_files:
                rel_str = str(file_path.relative_to(PROJECT_ROOT))
                if self._is_applied(rel_str):
                    skipped_cnt += 1
                    continue

                primary_table = MIGRATION_TABLE_MAP.get(file_path.name)
                if primary_table and self._is_table_exists(primary_table):
                    print(f"Baselining existing table '{primary_table}': {rel_str}")
                    self._record_applied(rel_str)
                    skipped_cnt += 1
                    continue

                print(f"Applying migration: {rel_str}")
                self._apply_file(file_path, rel_str)
                applied_cnt += 1

        return applied_cnt, skipped_cnt

    def close(self):
        if not self._external_conn and self.connection:
            self.connection.close()


if __name__ == "__main__":
    runner = MigrationRunner()
    applied, skipped = runner.run_all()
    runner.close()
    print(f"Migrations run completed: {applied} applied, {skipped} skipped.")
