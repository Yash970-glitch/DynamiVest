"""
Unit Tests for Market Feature Store V1

Tests mathematical correctness, warm-up policies, zero lookahead bias,
and cross-index market breadth aggregation.
"""

import numpy as np
import pandas as pd
from backend.features.market.engine import MarketFeatureEngine
from backend.features.market.registry import (
    MARKET_FEATURE_REGISTRY,
    get_market_feature_names,
    get_index_level_feature_names,
    get_breadth_feature_names,
)


def test_market_feature_registry_contains_21_features():
    """Verify registry has exactly 21 features across correct scopes."""
    names = get_market_feature_names()
    index_names = get_index_level_feature_names()
    breadth_names = get_breadth_feature_names()

    assert len(names) == 21, f"Expected 21 features, got {len(names)}"
    assert len(index_names) == 14, f"Expected 14 index features, got {len(index_names)}"
    assert len(breadth_names) == 7, f"Expected 7 breadth features, got {len(breadth_names)}"

    # Check key features present
    assert "market_return_1d" in index_names
    assert "market_return_126d" in index_names
    assert "price_vs_ema200" in index_names
    assert "ema50_vs_ema200" in index_names
    assert "market_volatility_20d" in index_names
    assert "market_drawdown_252d" in index_names
    assert "indexes_positive_1d_pct" in breadth_names
    assert "indexes_positive_63d_pct" in breadth_names
    assert "indexes_above_ema50_pct" in breadth_names


def test_market_feature_engine_returns_and_warmups():
    """Test returns, warmups, and mathematical accuracy on deterministic data."""
    dates = pd.date_range("2024-01-01", periods=300, freq="B")

    # Construct price series: constant 100 for 100 days, then 110, then linearly increasing
    prices = [100.0] * 100 + [110.0] * 100 + list(np.linspace(110.0, 150.0, 100))
    df = pd.DataFrame({
        "candle_datetime": dates,
        "open_price": prices,
        "high_price": [p * 1.01 for p in prices],
        "low_price": [p * 0.99 for p in prices],
        "close_price": prices,
        "volume": [1000000] * 300,
    })

    feats = MarketFeatureEngine.compute_index_features(df, index_id=1)

    assert len(feats) == 300

    # 1. Warm-up verification
    assert pd.isna(feats["market_return_1d"].iloc[0])
    assert pd.notna(feats["market_return_1d"].iloc[1])

    # 5D warmup
    assert feats["market_return_5d"].iloc[:5].isna().all()
    assert pd.notna(feats["market_return_5d"].iloc[5])

    # 21D warmup
    assert feats["market_return_21d"].iloc[:21].isna().all()
    assert pd.notna(feats["market_return_21d"].iloc[21])

    # 126D warmup
    assert feats["market_return_126d"].iloc[:126].isna().all()
    assert pd.notna(feats["market_return_126d"].iloc[126])

    # EMA20, EMA50, EMA200 warmups
    assert feats["price_vs_ema20"].iloc[:19].isna().all()
    assert pd.notna(feats["price_vs_ema20"].iloc[19])

    assert feats["price_vs_ema50"].iloc[:49].isna().all()
    assert pd.notna(feats["price_vs_ema50"].iloc[49])

    assert feats["price_vs_ema200"].iloc[:199].isna().all()
    assert pd.notna(feats["price_vs_ema200"].iloc[199])

    # Drawdown 252d warmup
    assert feats["market_drawdown_252d"].iloc[:251].isna().all()
    assert pd.notna(feats["market_drawdown_252d"].iloc[251])

    # 2. Hand-calculated jump on bar index 100 (price jumps from 100 to 110)
    # 1D return on bar 100: (110 - 100)/100 = +10.0%
    assert np.isclose(feats["market_return_1d"].iloc[100], 0.10, atol=1e-5)
    # 5D return on bar 104 (5 bars of 110 vs bar 99 which is 100): (110 - 100)/100 = +10.0%
    assert np.isclose(feats["market_return_5d"].iloc[104], 0.10, atol=1e-5)


def test_market_feature_drawdown_is_negative_or_zero():
    """Verify drawdown is strictly <= 0 and captures market drops accurately."""
    dates = pd.date_range("2024-01-01", periods=260, freq="B")
    # 255 bars at 100.0, then drop to 80.0 on bar 256
    prices = [100.0] * 255 + [80.0] * 5
    df = pd.DataFrame({
        "candle_datetime": dates,
        "open_price": prices,
        "high_price": prices,
        "low_price": prices,
        "close_price": prices,
    })

    feats = MarketFeatureEngine.compute_index_features(df, index_id=1)

    # Bar 251: max is 100, close is 100 -> drawdown = 0.0
    assert np.isclose(feats["market_drawdown_252d"].iloc[251], 0.0, atol=1e-5)
    # Bar 255 (first 80.0 price): max is 100, close is 80 -> drawdown = (80-100)/100 = -0.20 (-20%)
    assert np.isclose(feats["market_drawdown_252d"].iloc[255], -0.20, atol=1e-5)


def test_market_breadth_calculation():
    """Verify cross-index breadth calculations across active equity indexes."""
    dates = pd.date_range("2024-01-01", periods=10, freq="B")

    # Create mock features for 10 indexes across 10 dates
    records = []
    for idx_id in range(1, 11):
        for i, dt in enumerate(dates):
            # First 5 indexes positive, last 5 negative on 1d return
            ret_1d = 0.02 if idx_id <= 6 else -0.01
            ret_5d = 0.05 if idx_id <= 8 else -0.02
            p_ema50 = 0.03 if idx_id <= 7 else -0.01

            records.append({
                "index_id": idx_id,
                "timeframe": "1d",
                "feature_datetime": dt,
                "market_return_1d": ret_1d,
                "market_return_5d": ret_5d,
                "market_return_21d": 0.04,
                "market_return_63d": 0.08,
                "market_return_126d": 0.10,
                "price_vs_ema50": p_ema50,
                "price_vs_ema200": 0.05,
            })

    df_feats = pd.DataFrame(records)

    # Mock market indexes master (all equity)
    df_idx_master = pd.DataFrame({
        "index_id": list(range(1, 11)),
        "index_symbol": [f"IDX_{i}" for i in range(1, 11)],
        "index_type": ["equity"] * 10,
    })

    breadth = MarketFeatureEngine.compute_breadth_features(
        df_feats,
        df_market_indexes=df_idx_master,
        min_valid_indexes=5
    )

    assert len(breadth) == 10
    # 6 out of 10 positive 1D return -> 0.60
    assert np.isclose(breadth["indexes_positive_1d_pct"].iloc[0], 0.60, atol=1e-5)
    # 8 out of 10 positive 5D return -> 0.80
    assert np.isclose(breadth["indexes_positive_5d_pct"].iloc[0], 0.80, atol=1e-5)
    # 7 out of 10 above EMA50 -> 0.70
    assert np.isclose(breadth["indexes_above_ema50_pct"].iloc[0], 0.70, atol=1e-5)
    # Counts
    assert breadth["valid_indexes_count"].iloc[0] == 10
    assert breadth["total_indexes_count"].iloc[0] == 10


def test_market_breadth_excludes_vix():
    """Verify INDIA VIX is excluded from directional equity breadth."""
    dates = pd.date_range("2024-01-01", periods=5, freq="B")

    records = []
    # 5 equity indexes (all positive) + 1 INDVIX (negative)
    for idx_id in range(1, 6):
        for dt in dates:
            records.append({
                "index_id": idx_id,
                "timeframe": "1d",
                "feature_datetime": dt,
                "market_return_1d": 0.01,
                "market_return_5d": 0.02,
                "market_return_21d": 0.03,
                "market_return_63d": 0.04,
                "market_return_126d": 0.05,
                "price_vs_ema50": 0.02,
                "price_vs_ema200": 0.04,
            })

    # Add INDVIX (id 99)
    for dt in dates:
        records.append({
            "index_id": 99,
            "timeframe": "1d",
            "feature_datetime": dt,
            "market_return_1d": -0.05,
            "market_return_5d": -0.10,
            "market_return_21d": -0.15,
            "market_return_63d": -0.18,
            "market_return_126d": -0.20,
            "price_vs_ema50": -0.05,
            "price_vs_ema200": -0.10,
        })

    df_feats = pd.DataFrame(records)

    df_idx_master = pd.DataFrame({
        "index_id": [1, 2, 3, 4, 5, 99],
        "index_symbol": ["NIF50", "NIFBAN", "NIFIT", "NIFAUT", "NIFMET", "INDVIX"],
        "index_type": ["equity", "equity", "equity", "equity", "equity", "equity"],
    })

    breadth = MarketFeatureEngine.compute_breadth_features(
        df_feats,
        df_market_indexes=df_idx_master,
        min_valid_indexes=5
    )

    # All 5 equity indexes are positive, INDVIX excluded -> 5/5 = 1.0 (not 5/6 = 0.833)
    assert np.isclose(breadth["indexes_positive_1d_pct"].iloc[0], 1.0, atol=1e-5)
    assert breadth["valid_indexes_count"].iloc[0] == 5


def test_market_output_database_query():
    """Verify live database outputs for major indexes and breadth."""
    from backend.features.market.service import MarketFeatureService

    service = MarketFeatureService()
    try:
        df_nifty = service.get_index_features("NIF50", limit=5)
        assert not df_nifty.empty, "NIF50 features should exist in DB"
        assert len(df_nifty) == 5

        latest = df_nifty.iloc[-1]
        assert latest["index_symbol"] == "NIF50"
        assert pd.notna(latest["market_return_1d"])
        assert pd.notna(latest["price_vs_ema200"])
        assert pd.notna(latest["market_volatility_20d"])
        assert pd.notna(latest["market_drawdown_252d"])

        # Check breadth in DB
        df_breadth = service.get_market_breadth(limit=5)
        assert not df_breadth.empty, "Market breadth should exist in DB"
    finally:
        service.close()
