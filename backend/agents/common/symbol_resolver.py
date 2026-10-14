"""
Shared company resolver.

Resolves a user-supplied ticker or name to exactly one company, preferring an
exact symbol match, then an exact normalised name, then a prefix match, then a
substring match. Ties break on the shortest symbol so that "TCS" can never
resolve to "TCSBANK" ahead of "TCS".
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class ResolvedCompany:
    company_id: int
    symbol: str
    company_name: str
    sector_id: Optional[int]
    sector_name: Optional[str]
    industry_id: Optional[int]
    industry_name: Optional[str]


_RESOLVE_SQL = """
    SELECT c.company_id, c.symbol, c.company_name,
           c.sector_id, s.sector_name, c.industry_id, i.industry_name
    FROM companies c
    LEFT JOIN sectors s ON c.sector_id = s.sector_id
    LEFT JOIN industries i ON c.industry_id = i.industry_id
    WHERE UPPER(c.symbol) = %(sym)s
       OR LOWER(REGEXP_REPLACE(c.symbol, '[^A-Za-z0-9]', '', 'g')) LIKE %(norm_like)s
       OR LOWER(REGEXP_REPLACE(c.company_name, '[^A-Za-z0-9]', '', 'g')) LIKE %(norm_like)s
    ORDER BY
        CASE
            WHEN UPPER(c.symbol) = %(sym)s THEN 0
            WHEN LOWER(REGEXP_REPLACE(c.symbol, '[^A-Za-z0-9]', '', 'g')) = %(norm)s THEN 1
            WHEN LOWER(REGEXP_REPLACE(c.company_name, '[^A-Za-z0-9]', '', 'g')) = %(norm)s THEN 2
            WHEN LOWER(REGEXP_REPLACE(c.symbol, '[^A-Za-z0-9]', '', 'g')) LIKE %(norm_prefix)s THEN 3
            WHEN LOWER(REGEXP_REPLACE(c.company_name, '[^A-Za-z0-9]', '', 'g')) LIKE %(norm_prefix)s THEN 4
            ELSE 5
        END,
        LENGTH(c.symbol) ASC,
        c.company_id ASC
    LIMIT 1;
"""


def normalise(query: str) -> str:
    return "".join(ch for ch in query.lower() if ch.isalnum())


def resolve_company(connection, query: str) -> Optional[ResolvedCompany]:
    sym = (query or "").strip().upper()
    norm = normalise(sym)
    if not norm:
        return None
    cursor = connection.cursor()
    try:
        cursor.execute(
            _RESOLVE_SQL,
            {"sym": sym, "norm": norm, "norm_like": f"%{norm}%", "norm_prefix": f"{norm}%"},
        )
        row = cursor.fetchone()
    finally:
        cursor.close()
    if not row:
        return None
    return ResolvedCompany(*row)
