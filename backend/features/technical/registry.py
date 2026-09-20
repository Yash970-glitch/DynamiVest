"""
Technical Feature Registry

Defines official metadata, formula specifications, lookback requirements,
and versioning for the 14 approved V1 Technical Features.
"""

from typing import Any, Dict


FEATURE_REGISTRY: Dict[str, Dict[str, Any]] = {
    # ----------------------------------------------------
    # Trend Features (5)
    # ----------------------------------------------------
    "price_vs_ema20": {
        "category": "trend",
        "description": "Normalized distance of current close price from 20-period EMA",
        "formula": "close / EMA(close, 20) - 1",
        "lookback": 20,
        "version": "v1",
    },
    "price_vs_ema50": {
        "category": "trend",
        "description": "Normalized distance of current close price from 50-period EMA",
        "formula": "close / EMA(close, 50) - 1",
        "lookback": 50,
        "version": "v1",
    },
    "price_vs_ema200": {
        "category": "trend",
        "description": "Normalized distance of current close price from 200-period EMA",
        "formula": "close / EMA(close, 200) - 1",
        "lookback": 200,
        "version": "v1",
    },
    "ema20_vs_ema50": {
        "category": "trend",
        "description": "Relative ratio between short-term (20) and medium-term (50) EMA",
        "formula": "EMA(close, 20) / EMA(close, 50) - 1",
        "lookback": 50,
        "version": "v1",
    },
    "ema50_vs_ema200": {
        "category": "trend",
        "description": "Relative ratio between medium-term (50) and long-term (200) EMA (Golden/Death cross state)",
        "formula": "EMA(close, 50) / EMA(close, 200) - 1",
        "lookback": 200,
        "version": "v1",
    },

    # ----------------------------------------------------
    # Momentum Features (5)
    # ----------------------------------------------------
    "return_5d": {
        "category": "momentum",
        "description": "5-trading-day percentage return",
        "formula": "close_t / close_{t-5} - 1",
        "lookback": 5,
        "version": "v1",
    },
    "return_20d": {
        "category": "momentum",
        "description": "20-trading-day (~1 month) percentage return",
        "formula": "close_t / close_{t-20} - 1",
        "lookback": 20,
        "version": "v1",
    },
    "return_60d": {
        "category": "momentum",
        "description": "60-trading-day (~1 quarter) percentage return",
        "formula": "close_t / close_{t-60} - 1",
        "lookback": 60,
        "version": "v1",
    },
    "rsi_14": {
        "category": "momentum",
        "description": "14-period Relative Strength Index using Wilder's exponential smoothing",
        "formula": "100 - (100 / (1 + RS)), RS = WilderEMA(Gain, 14) / WilderEMA(Loss, 14)",
        "lookback": 14,
        "version": "v1",
    },
    "macd_histogram": {
        "category": "momentum",
        "description": "Standard MACD Histogram (12, 26, 9)",
        "formula": "MACD_Line(EMA12 - EMA26) - Signal_Line(EMA9 of MACD_Line)",
        "lookback": 35,
        "version": "v1",
    },

    # ----------------------------------------------------
    # Volatility & Risk Features (3)
    # ----------------------------------------------------
    "atr_pct": {
        "category": "volatility",
        "description": "14-period Average True Range normalized by current close price",
        "formula": "ATR(14) / close",
        "lookback": 14,
        "version": "v1",
    },
    "volatility_20d": {
        "category": "volatility",
        "description": "20-day annualized realized return volatility",
        "formula": "std(daily_returns, 20) * sqrt(252)",
        "lookback": 20,
        "version": "v1",
    },
    "drawdown_252d": {
        "category": "risk",
        "description": "Current drawdown percentage from 252-trading-day rolling peak close",
        "formula": "close / max_{252}(close) - 1",
        "lookback": 252,
        "version": "v1",
    },

    # ----------------------------------------------------
    # Volume Features (1)
    # ----------------------------------------------------
    "volume_ratio_20d": {
        "category": "volume",
        "description": "Current trading volume divided by 20-day SMA volume",
        "formula": "volume / SMA(volume, 20)",
        "lookback": 20,
        "version": "v1",
    },
}


def get_feature_names() -> list[str]:
    """Return all registered feature names."""
    return list(FEATURE_REGISTRY.keys())


def get_feature_metadata(feature_name: str) -> Dict[str, Any]:
    """Retrieve metadata for a specific registered feature."""
    if feature_name not in FEATURE_REGISTRY:
        raise KeyError(f"Feature '{feature_name}' not registered in Technical Feature Registry.")
    return FEATURE_REGISTRY[feature_name]
