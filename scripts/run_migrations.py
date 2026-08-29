"""
CLI Migration Runner Script

Usage:
    .venv/bin/python -m scripts.run_migrations
"""

from backend.database.migrations.runner import MigrationRunner


def main():

    print("=" * 70)
    print("DynamiVest - Database Migration Runner")
    print("=" * 70)

    runner = MigrationRunner()

    try:
        applied, skipped = runner.run_all()

        print()
        print("=" * 70)
        print("Migration Summary")
        print("=" * 70)
        print(f"Applied Migrations : {applied}")
        print(f"Skipped Migrations : {skipped}")
        print("✓ All migrations up to date.")

    finally:
        runner.close()


if __name__ == "__main__":
    main()
