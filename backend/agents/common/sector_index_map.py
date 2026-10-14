"""
Maps a company's sector label (FinEdge industry-level names such as
"Iron & Steel" or "Private Sector Bank") to the closest NSE sector index we
store prices for.

Rules are ordered, matched on whole words, and the first match wins, so
"Financial Technology (Fintech)" maps to financial services rather than IT,
and "Capital Goods" no longer matches the substring "it". Sectors with no
reasonable index return None and the caller falls back to the broad market.
"""

import re
from typing import List, Optional, Tuple

# (index_symbol, keyword phrases). Phrases are matched as whole words.
_RULES: List[Tuple[str, List[str]]] = [
    ("NIFFINSER", ["fintech", "financial technology", "nbfc", "non banking", "housing finance",
                   "microfinance", "insurance", "asset management", "stockbroking", "depositories",
                   "exchange and data platform", "financial", "finance", "investment company",
                   "holding company"]),
    ("NIFBAN", ["bank"]),
    ("NIFPHA", ["pharmaceuticals", "pharma", "healthcare", "hospital", "medical", "biotech"]),
    ("NIFIT", ["software", "it enabled", "information technology", "computers", "bpo", "kpo",
               "business process outsourcing"]),
    ("NIFAUT", ["auto", "automobile", "wheelers", "passenger cars", "tyres", "commercial vehicles",
                "tractors", "construction vehicles"]),
    ("NIFFMC", ["fmcg", "personal care", "packaged foods", "food", "breweries", "distilleries",
                "beverages", "tea", "coffee", "edible oil", "cigarettes", "tobacco", "sugar"]),
    ("NIFOILGAS", ["refineries", "oil", "gas", "lpg", "cng", "petrochemicals", "lubricants"]),
    ("NIFENE", ["power", "utilities", "coal"]),
    ("NIFMET", ["steel", "aluminium", "zinc", "copper", "metals", "mining", "industrial minerals"]),
    ("NIFREA", ["realty", "real estate", "residential"]),
    ("NIFCHE", ["chemicals", "carbon black", "fertilizers", "pesticides", "agrochemicals",
                "industrial gases", "explosives"]),
    ("NIFCONDUR", ["household appliances", "consumer electronics", "consumer durables", "gems",
                   "jewellery", "footwear", "ceramics", "paints"]),
    ("NIFINF", ["construction", "cement", "capital goods", "electrical equipment", "port", "airport",
                "telecom", "logistics", "railway", "ship building", "infrastructure"]),
]


def _contains_phrase(text: str, phrase: str) -> bool:
    return re.search(r"\b" + re.escape(phrase) + r"s?\b", text) is not None


def map_sector_to_index(sector_name: Optional[str]) -> Optional[str]:
    if not sector_name:
        return None
    text = re.sub(r"[^a-z0-9& ]+", " ", sector_name.lower())
    for index_symbol, phrases in _RULES:
        if any(_contains_phrase(text, p) for p in phrases):
            return index_symbol
    return None
