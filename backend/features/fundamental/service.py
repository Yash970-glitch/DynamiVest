"""
Fundamental Feature Service

Provides query APIs and fundamental health assessments for the
Fundamental Analysis Agent, Risk Agent, Portfolio Agent, and LLM Reasoning Agents.
"""

from typing import Any, Dict, List, Optional, Tuple
from backend.database.connection import get_connection


class FundamentalFeatureService:

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()

    def _resolve_company(self, cursor, symbol: str) -> Optional[Tuple[int, str, str]]:
        """
        Resolve company by exact symbol, or fallback to normalized symbol / company_name.
        Returns (company_id, symbol, company_name) or None.
        """
        clean_sym = symbol.strip().upper()
        norm_query = "".join(c for c in clean_sym.lower() if c.isalnum())

        # 1. Exact match on symbol
        cursor.execute(
            "SELECT company_id, symbol, company_name FROM companies WHERE UPPER(symbol) = %s LIMIT 1;",
            (clean_sym,)
        )
        row = cursor.fetchone()
        if row:
            return row

        # 2. Fuzzy/normalized match on symbol or company_name
        cursor.execute(
            """
            SELECT company_id, symbol, company_name
            FROM companies
            WHERE UPPER(symbol) = %s
               OR symbol ILIKE %s
               OR company_name ILIKE %s
               OR LOWER(REPLACE(REPLACE(company_name, ' ', ''), '-', '')) ILIKE %s
               OR LOWER(REPLACE(REPLACE(symbol, ' ', ''), '-', '')) ILIKE %s
            ORDER BY 
                CASE 
                    WHEN UPPER(symbol) = %s THEN 0
                    WHEN LOWER(REPLACE(symbol, ' ', '')) = %s THEN 1
                    WHEN LOWER(REPLACE(company_name, ' ', '')) ILIKE %s THEN 2
                    ELSE 3
                END, 
                company_id ASC
            LIMIT 1;
            """,
            (clean_sym, f"%{clean_sym}%", f"%{clean_sym}%", f"%{norm_query}%", f"%{norm_query}%", clean_sym, norm_query, f"%{norm_query}%")
        )
        return cursor.fetchone()

    def get_latest_fundamentals(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve the latest precomputed quarterly and annual fundamental features for a company.
        """
        cursor = self.connection.cursor()
        try:
            company = self._resolve_company(cursor, symbol)
            if not company:
                return None

            company_id, resolved_symbol, company_name = company

            # 1. Latest Quarterly Features
            cursor.execute(
                """
                SELECT *
                FROM fundamental_features
                WHERE company_id = %s AND period_type = 'quarterly'
                ORDER BY period_end_date DESC
                LIMIT 1;
                """,
                (company_id,),
            )
            cols_q = [desc[0] for desc in cursor.description]
            row_q = cursor.fetchone()

            # 2. Latest Annual Features
            cursor.execute(
                """
                SELECT *
                FROM fundamental_features
                WHERE company_id = %s AND period_type = 'annual'
                ORDER BY period_end_date DESC
                LIMIT 1;
                """,
                (company_id,),
            )
            cols_a = [desc[0] for desc in cursor.description]
            row_a = cursor.fetchone()

            if not row_q and not row_a:
                return None

            return {
                "symbol": resolved_symbol,
                "company_name": company_name,
                "quarterly": dict(zip(cols_q, row_q)) if row_q else None,
                "annual": dict(zip(cols_a, row_a)) if row_a else None,
            }
        finally:
            cursor.close()

    def get_historical_fundamentals(
        self,
        symbol: str,
        period_type: str = "quarterly",
        limit: int = 12
    ) -> List[Dict[str, Any]]:
        """
        Retrieve historical fundamental features ordered chronologically ascending.
        """
        cursor = self.connection.cursor()
        try:
            company = self._resolve_company(cursor, symbol)
            if not company:
                return []

            company_id, resolved_symbol, company_name = company

            cursor.execute(
                """
                SELECT *
                FROM fundamental_features
                WHERE company_id = %s AND period_type = %s
                ORDER BY period_end_date DESC
                LIMIT %s;
                """,
                (company_id, period_type, limit),
            )
            cols = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
            if not rows:
                return []

            results = []
            for r in rows:
                item = dict(zip(cols, r))
                item["symbol"] = resolved_symbol
                item["company_name"] = company_name
                results.append(item)
            return list(reversed(results))
        finally:
            cursor.close()

    def close(self):
        if not self._external_conn and self.connection:
            self.connection.close()
