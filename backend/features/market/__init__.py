"""
Market Feature Store Package (V1)

Provides registry, calculation engine, database loader, and query service
for market index-level indicators and cross-index market breadth features.
"""

from backend.features.market.registry import (
    MARKET_FEATURE_REGISTRY,
    get_market_feature_names,
    get_index_level_feature_names,
    get_breadth_feature_names,
)
from backend.features.market.engine import MarketFeatureEngine
from backend.features.market.feature_loader import MarketFeatureLoader
from backend.features.market.service import MarketFeatureService

__all__ = [
    "MARKET_FEATURE_REGISTRY",
    "get_market_feature_names",
    "get_index_level_feature_names",
    "get_breadth_feature_names",
    "MarketFeatureEngine",
    "MarketFeatureLoader",
    "MarketFeatureService",
]
