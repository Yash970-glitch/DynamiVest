"""
Market Feature Registry

Defines official metadata, formula specifications, lookback requirements,
and versioning for all 21 approved V1 Market Features across 4 groups:
Returns, Market Trend, Volatility & Risk, and Cross-Index Market Breadth.
"""

from typing import Any, Dict, List


MARKET_FEATURE_REGISTRY: Dict[str, Dict[str, Any]] = {
    # ====================================================
    # A. MARKET RETURNS (5)
    # ====================================================
    "market_return_1d": {
        "category": "returns",
        "scope": "index",
        "description": "1 Trading Day Index Return",
        "formula": "(Close_t / Close_{t-1}) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 1,
        "null_policy": "NULL if < 1 prior trading day observation",
        "point_in_time_rule": "Strictly historical close prices on or before date t",
        "calculation_version": "v1",
    },
    "market_return_5d": {
        "category": "returns",
        "scope": "index",
        "description": "5 Trading Days (~1 Week) Index Return",
        "formula": "(Close_t / Close_{t-5}) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 5,
        "null_policy": "NULL if < 5 prior trading day observations",
        "point_in_time_rule": "Strictly historical close prices on or before date t",
        "calculation_version": "v1",
    },
    "market_return_21d": {
        "category": "returns",
        "scope": "index",
        "description": "21 Trading Days (~1 Month) Index Return",
        "formula": "(Close_t / Close_{t-21}) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 21,
        "null_policy": "NULL if < 21 prior trading day observations",
        "point_in_time_rule": "Strictly historical close prices on or before date t",
        "calculation_version": "v1",
    },
    "market_return_63d": {
        "category": "returns",
        "scope": "index",
        "description": "63 Trading Days (~3 Months / Quarter) Index Return",
        "formula": "(Close_t / Close_{t-63}) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 63,
        "null_policy": "NULL if < 63 prior trading day observations",
        "point_in_time_rule": "Strictly historical close prices on or before date t",
        "calculation_version": "v1",
    },
    "market_return_126d": {
        "category": "returns",
        "scope": "index",
        "description": "126 Trading Days (~6 Months / Half-Year) Index Return",
        "formula": "(Close_t / Close_{t-126}) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 126,
        "null_policy": "NULL if < 126 prior trading day observations",
        "point_in_time_rule": "Strictly historical close prices on or before date t",
        "calculation_version": "v1",
    },

    # ====================================================
    # B. MARKET TREND (5)
    # ====================================================
    "price_vs_ema20": {
        "category": "trend",
        "scope": "index",
        "description": "Percentage distance between Close and 20-day Exponential Moving Average",
        "formula": "(Close / EMA20) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 20,
        "null_policy": "NULL if < 20 historical observations",
        "point_in_time_rule": "Standard EMA using alpha = 2/(20+1), unshifted prior history",
        "calculation_version": "v1",
    },
    "price_vs_ema50": {
        "category": "trend",
        "scope": "index",
        "description": "Percentage distance between Close and 50-day Exponential Moving Average",
        "formula": "(Close / EMA50) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 50,
        "null_policy": "NULL if < 50 historical observations",
        "point_in_time_rule": "Standard EMA using alpha = 2/(50+1), unshifted prior history",
        "calculation_version": "v1",
    },
    "price_vs_ema200": {
        "category": "trend",
        "scope": "index",
        "description": "Percentage distance between Close and 200-day Exponential Moving Average (Long-Term Trend Benchmark)",
        "formula": "(Close / EMA200) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 200,
        "null_policy": "NULL if < 200 historical observations",
        "point_in_time_rule": "Standard EMA using alpha = 2/(200+1), unshifted prior history",
        "calculation_version": "v1",
    },
    "ema20_vs_ema50": {
        "category": "trend",
        "scope": "index",
        "description": "Percentage spread between 20-day EMA and 50-day EMA (Medium-Term Trend Alignment)",
        "formula": "(EMA20 / EMA50) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 50,
        "null_policy": "NULL if < 50 historical observations",
        "point_in_time_rule": "Strict point-in-time EMAs on or before date t",
        "calculation_version": "v1",
    },
    "ema50_vs_ema200": {
        "category": "trend",
        "scope": "index",
        "description": "Percentage spread between 50-day EMA and 200-day EMA (Golden / Death Cross Regime Indicator)",
        "formula": "(EMA50 / EMA200) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 200,
        "null_policy": "NULL if < 200 historical observations",
        "point_in_time_rule": "Strict point-in-time EMAs on or before date t",
        "calculation_version": "v1",
    },

    # ====================================================
    # C. MARKET VOLATILITY & RISK (4)
    # ====================================================
    "market_volatility_20d": {
        "category": "volatility",
        "scope": "index",
        "description": "20-Day Annualized Realized Volatility of Daily Returns",
        "formula": "std(daily_returns, 20) * sqrt(252)",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 20,
        "null_policy": "NULL if < 20 valid daily return observations (ddof=1)",
        "point_in_time_rule": "Rolling 20 trading days sample standard deviation",
        "calculation_version": "v1",
    },
    "market_volatility_60d": {
        "category": "volatility",
        "scope": "index",
        "description": "60-Day Annualized Realized Volatility of Daily Returns",
        "formula": "std(daily_returns, 60) * sqrt(252)",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 60,
        "null_policy": "NULL if < 60 valid daily return observations (ddof=1)",
        "point_in_time_rule": "Rolling 60 trading days sample standard deviation",
        "calculation_version": "v1",
    },
    "market_atr_pct": {
        "category": "volatility",
        "scope": "index",
        "description": "14-Period Wilder Average True Range as a percentage of Close Price",
        "formula": "ATR14 / Close",
        "source_fields": ["high_price", "low_price", "close_price"],
        "timeframe": "1d",
        "warmup_period": 14,
        "null_policy": "NULL if < 14 historical bars",
        "point_in_time_rule": "True Range max(H-L, |H-C_{t-1}|, |L-C_{t-1}|) smoothed via alpha=1/14",
        "calculation_version": "v1",
    },
    "market_drawdown_252d": {
        "category": "risk",
        "scope": "index",
        "description": "252-Trading-Day (1-Year) Rolling Drawdown from Peak (negative percentage)",
        "formula": "(Close / Rolling_Max_Close_252D) - 1",
        "source_fields": ["close_price"],
        "timeframe": "1d",
        "warmup_period": 252,
        "null_policy": "NULL if < 252 historical observations",
        "point_in_time_rule": "Strictly negative/zero value measuring distance from 252-day high",
        "calculation_version": "v1",
    },

    # ====================================================
    # D. CROSS-INDEX MARKET BREADTH (6)
    # ====================================================
    "indexes_positive_1d_pct": {
        "category": "breadth",
        "scope": "aggregate",
        "description": "Percentage of active equity indexes with positive 1-day return",
        "formula": "Count(market_return_1d > 0) / Count(valid indexes)",
        "source_fields": ["market_return_1d"],
        "timeframe": "1d",
        "warmup_period": 1,
        "null_policy": "NULL if valid indexes count < min_threshold (5)",
        "point_in_time_rule": "Aggregated across valid equity index observations on date t",
        "calculation_version": "v1",
    },
    "indexes_positive_5d_pct": {
        "category": "breadth",
        "scope": "aggregate",
        "description": "Percentage of active equity indexes with positive 5-day return",
        "formula": "Count(market_return_5d > 0) / Count(valid indexes)",
        "source_fields": ["market_return_5d"],
        "timeframe": "1d",
        "warmup_period": 5,
        "null_policy": "NULL if valid indexes count < min_threshold (5)",
        "point_in_time_rule": "Aggregated across valid equity index observations on date t",
        "calculation_version": "v1",
    },
    "indexes_positive_21d_pct": {
        "category": "breadth",
        "scope": "aggregate",
        "description": "Percentage of active equity indexes with positive 21-day return",
        "formula": "Count(market_return_21d > 0) / Count(valid indexes)",
        "source_fields": ["market_return_21d"],
        "timeframe": "1d",
        "warmup_period": 21,
        "null_policy": "NULL if valid indexes count < min_threshold (5)",
        "point_in_time_rule": "Aggregated across valid equity index observations on date t",
        "calculation_version": "v1",
    },
    "indexes_positive_63d_pct": {
        "category": "breadth",
        "scope": "aggregate",
        "description": "Percentage of active equity indexes with positive 63-day return",
        "formula": "Count(market_return_63d > 0) / Count(valid indexes)",
        "source_fields": ["market_return_63d"],
        "timeframe": "1d",
        "warmup_period": 63,
        "null_policy": "NULL if valid indexes count < min_threshold (5)",
        "point_in_time_rule": "Aggregated across valid equity index observations on date t",
        "calculation_version": "v1",
    },
    "indexes_positive_126d_pct": {
        "category": "breadth",
        "scope": "aggregate",
        "description": "Percentage of active equity indexes with positive 126-day return",
        "formula": "Count(market_return_126d > 0) / Count(valid indexes)",
        "source_fields": ["market_return_126d"],
        "timeframe": "1d",
        "warmup_period": 126,
        "null_policy": "NULL if valid indexes count < min_threshold (5)",
        "point_in_time_rule": "Aggregated across valid equity index observations on date t",
        "calculation_version": "v1",
    },
    "indexes_above_ema50_pct": {
        "category": "breadth",
        "scope": "aggregate",
        "description": "Percentage of active equity indexes trading above their 50-day EMA",
        "formula": "Count(Close > EMA50) / Count(valid indexes)",
        "source_fields": ["price_vs_ema50"],
        "timeframe": "1d",
        "warmup_period": 50,
        "null_policy": "NULL if valid indexes count < min_threshold (5)",
        "point_in_time_rule": "Aggregated across valid equity index observations on date t",
        "calculation_version": "v1",
    },
    "indexes_above_ema200_pct": {
        "category": "breadth",
        "scope": "aggregate",
        "description": "Percentage of active equity indexes trading above their 200-day EMA (Market Trend Health)",
        "formula": "Count(Close > EMA200) / Count(valid indexes)",
        "source_fields": ["price_vs_ema200"],
        "timeframe": "1d",
        "warmup_period": 200,
        "null_policy": "NULL if valid indexes count < min_threshold (5)",
        "point_in_time_rule": "Aggregated across valid equity index observations on date t",
        "calculation_version": "v1",
    },
}


def get_market_feature_names() -> List[str]:
    """Return all 21 market feature names."""
    return list(MARKET_FEATURE_REGISTRY.keys())


def get_index_level_feature_names() -> List[str]:
    """Return the 14 index-level market feature names."""
    return [k for k, v in MARKET_FEATURE_REGISTRY.items() if v["scope"] == "index"]


def get_breadth_feature_names() -> List[str]:
    """Return the 6 market breadth aggregate feature names."""
    return [k for k, v in MARKET_FEATURE_REGISTRY.items() if v["scope"] == "aggregate"]


def get_market_feature_metadata(feature_name: str) -> Dict[str, Any]:
    """Retrieve metadata dictionary for a specific feature."""
    if feature_name not in MARKET_FEATURE_REGISTRY:
        raise KeyError(f"Feature '{feature_name}' not found in Market Feature Registry.")
    return MARKET_FEATURE_REGISTRY[feature_name]
