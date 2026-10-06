"""
Entity Resolver for Indian Equities and Macro Assets

Maps Marketaux symbols (e.g. 'RELIANCE.NS', 'TCS.NS', 'ITC.BO') and entity
names to DynamiVest's internal `companies` and `sectors` database tables.
"""

import logging
import re
from typing import Any, Dict, List, Optional
from backend.database.connection import get_connection

logger = logging.getLogger(__name__)


class EntityResolver:
    """
    In-memory cached resolver mapping external tickers and company names
    to DynamiVest companies and sectors.
    """

    def __init__(self):
        self._symbol_cache: Dict[str, Dict[str, Any]] = {}
        self._name_cache: Dict[str, Dict[str, Any]] = {}
        self._initialized = False

    def _ensure_cache_loaded(self) -> None:
        """Load company metadata from PostgreSQL once into memory."""
        if self._initialized:
            return

        try:
            conn = get_connection()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT c.company_id, c.symbol, c.company_name, c.sector_id, s.sector_name
                    FROM companies c
                    LEFT JOIN sectors s ON c.sector_id = s.sector_id;
                    """
                )
                rows = cur.fetchall()
                for row in rows:
                    comp_id, sym, name, sec_id, sec_name = row
                    data = {
                        "company_id": comp_id,
                        "symbol": sym,
                        "company_name": name,
                        "sector_id": sec_id,
                        "sector_name": sec_name,
                    }
                    clean_sym = sym.upper().strip()
                    self._symbol_cache[clean_sym] = data
                    self._symbol_cache[f"{clean_sym}.NS"] = data
                    self._symbol_cache[f"{clean_sym}.BO"] = data

                    # Normalized clean name for fuzzy matching
                    clean_name = self._normalize_name(name)
                    if clean_name:
                        self._name_cache[clean_name] = data

            conn.close()
            self._initialized = True
        except Exception as e:
            logger.error(f"Failed to load entity lookup cache: {e}")

    @staticmethod
    def _normalize_name(name: str) -> str:
        """Strip suffixes like Ltd, Limited, Industries, etc. for cleaner string matching."""
        if not name:
            return ""
        s = name.lower()
        s = re.sub(r"\b(ltd|limited|industries|corp|corporation|bank|india)\b", "", s)
        s = re.sub(r"[^\w\s]", "", s)
        return " ".join(s.split())

    def resolve_symbol(self, raw_symbol: str) -> Optional[Dict[str, Any]]:
        """
        Resolve a ticker string (e.g. 'RELIANCE.NS', 'TCS', 'INFY.BO') to company record.
        """
        self._ensure_cache_loaded()
        if not raw_symbol:
            return None

        clean = raw_symbol.upper().strip()
        if clean in self._symbol_cache:
            return self._symbol_cache[clean]

        # Try stripping .NS or .BO suffix
        base_sym = clean.split(".")[0]
        if base_sym in self._symbol_cache:
            return self._symbol_cache[base_sym]

        return None

    def resolve_by_name(self, name_str: str) -> Optional[Dict[str, Any]]:
        """
        Resolve an entity by company name string.
        """
        self._ensure_cache_loaded()
        if not name_str:
            return None

        clean = self._normalize_name(name_str)
        if clean in self._name_cache:
            return self._name_cache[clean]

        # Partial substring match against loaded names
        for known_clean, data in self._name_cache.items():
            if len(known_clean) > 3 and (known_clean in clean or clean in known_clean):
                return data

        return None

    def resolve_entities(self, entities: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Process a list of entity dicts from Marketaux article payload and return matched companies.
        """
        resolved = []
        for ent in entities:
            sym = ent.get("symbol")
            name = ent.get("name")
            match = None
            if sym:
                match = self.resolve_symbol(sym)
            if not match and name:
                match = self.resolve_by_name(name)

            if match:
                resolved.append({
                    **match,
                    "sentiment_score": ent.get("sentiment_score", 0.0),
                    "match_score": ent.get("match_score", 1.0),
                })
        return resolved
