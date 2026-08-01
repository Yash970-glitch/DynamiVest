"""
Generic Database Loader

Purpose:
    Reusable database operations for ETL pipelines.
"""

from backend.database.connection import get_connection


class BaseLoader:
    """
    Generic PostgreSQL Loader
    """

    def __init__(self, connection=None):
        if connection:
            self.connection = connection
            self._owns_connection = False
        else:
            self.connection = get_connection()
            self._owns_connection = True

        self.cursor = self.connection.cursor()

    # --------------------------------------------------
    # Transaction Management
    # --------------------------------------------------

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.cursor.close()

        if self._owns_connection:
            self.connection.close()

    # --------------------------------------------------
    # Generic Queries
    # --------------------------------------------------

    def execute(self, query, params=None):
        self.cursor.execute(query, params)

    def fetch_one(self, query, params=None):
        self.cursor.execute(query, params)
        return self.cursor.fetchone()

    def fetch_all(self, query, params=None):
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    # --------------------------------------------------
    # CRUD Operations
    # --------------------------------------------------

    def insert(self, query, params=None):
        self.execute(query, params)

    def update(self, query, params=None):
        self.execute(query, params)

    def upsert(self, query, params=None):
        self.execute(query, params)

    # --------------------------------------------------
    # Helper Methods
    # --------------------------------------------------

    def get_provider_id(self, provider_name):
        """
        Return provider_id from provider name.
        """

        row = self.fetch_one(
            """
            SELECT provider_id
            FROM data_providers
            WHERE provider_name = %s;
            """,
            (provider_name,),
        )

        if row is None:
            raise ValueError(f"Provider '{provider_name}' not found.")

        return row[0]

    def get_company_id(self, symbol):
        """
        Return company_id from company symbol.
        """

        row = self.fetch_one(
            """
            SELECT company_id
            FROM companies
            WHERE symbol = %s;
            """,
            (symbol,),
        )

        if row is None:
            raise ValueError(f"Company '{symbol}' not found.")

        return row[0]
        
    def get_or_create(
        self,
        table,
        id_column,
        key_column,
        value,
        extra_columns=None,
        extra_values=None,
    ):
        """
        Return existing ID or create a new record.
        """

        row = self.fetch_one(
            f"""
            SELECT {id_column}
            FROM {table}
            WHERE {key_column} = %s;
            """,
            (value,),
        )

        if row:
            return row[0]

        columns = [key_column]
        values = [value]

        if extra_columns:
            columns.extend(extra_columns)

        if extra_values:
            values.extend(extra_values)

        placeholders = ", ".join(["%s"] * len(values))
        column_names = ", ".join(columns)

        row = self.fetch_one(
            f"""
            INSERT INTO {table}
            ({column_names})
            VALUES ({placeholders})
            RETURNING {id_column};
            """,
            tuple(values),
        )

        return row[0]