"""
Unit Tests for Technical Feature Engine and Registry
"""

import numpy as np
import pandas as pd
from backend.features.technical.engine import TechnicalFeatureEngine
from backend.features.technical.registry import FEATURE_REGISTRY, get_feature_names


def test_feature_registry_contains_14_features():
    names = get_feature_names()
    assert len(names) == 14
    assert "price_vs_ema20" in names
    assert "rsi_14" in names
    assert "macd_histogram" in names
    assert "volatility_20d" in names
    assert "drawdown_252d" in names
    assert "volume_ratio_20d" in names


def test_technical_feature_engine_computation():
    dates = pd.date_range("2023-01-01", periods=300, freq="B")
    np.random.seed(42)
    prices = 100.0 + np.cumsum(np.random.randn(300) * 1.5)
    highs = prices + np.random.uniform(0.5, 2.0, size=300)
    lows = prices - np.random.uniform(0.5, 2.0, size=300)
    volumes = np.random.randint(100000, 1000000, size=300)

    df = pd.DataFrame({
        "candle_datetime": dates,
        "open_price": prices,
        "high_price": highs,
        "low_price": lows,
        "close_price": prices,
        "volume": volumes,
    })

    features = TechnicalFeatureEngine.compute_features(df, calculation_version="v1")

    assert len(features) == 300
    assert "rsi_14" in features.columns
    assert "macd_histogram" in features.columns
    assert "price_vs_ema200" in features.columns
    assert "drawdown_252d" in features.columns

    # Warm-up check: first 14 periods of RSI should be NaN
    assert pd.isna(features["rsi_14"].iloc[10])
    # Post-warm-up RSI should be valid float between 0 and 100
    assert 0.0 <= features["rsi_14"].iloc[-1] <= 100.0

    # Drawdown <= 0
    assert features["drawdown_252d"].iloc[-1] <= 0.0
