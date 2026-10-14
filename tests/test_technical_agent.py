"""
Unit Tests for Technical Analysis Agent

Tests:
1. Data Schemas and serialization
2. Deterministic Technical Analyzer
3. Market Structure & Support / Resistance Analyzer
4. Pattern & Relationship Model
5. Baseline Forecasting Engine
6. Technical Analysis Agent end-to-end integration
"""

import numpy as np
import pandas as pd
from datetime import datetime, date, timedelta

from backend.agents.technical.schema import (
    SecurityInfo,
    TechnicalState,
    IndicatorEvidence,
    HistoricalPatternMatch,
    PatternRelationshipAnalysis,
    ForecastPathPoint,
    PriceForecast,
    PriceLevelZone,
    SupportResistanceAnalysis,
    TechnicalSynthesis,
    ChartDataSeries,
    TechnicalAnalysisReport,
)
from backend.agents.technical.deterministic import DeterministicTechnicalAnalyzer
from backend.agents.technical.market_structure import MarketStructureAnalyzer
from backend.agents.technical.pattern_model import PatternRelationshipModel
from backend.agents.technical.baseline_forecaster import GBMBaselineForecaster


def _generate_mock_data(n: int = 200):
    dates = pd.date_range("2024-01-01", periods=n, freq="B")
    np.random.seed(42)
    # Price random walk with drift
    returns = np.random.normal(0.001, 0.015, n)
    price = 1000.0 * np.exp(np.cumsum(returns))
    high = price * (1.0 + np.random.uniform(0.002, 0.015, n))
    low = price * (1.0 - np.random.uniform(0.002, 0.015, n))
    open_p = low + (high - low) * np.random.uniform(0.2, 0.8, n)
    vol = np.random.uniform(100_000, 500_000, n)

    df_prices = pd.DataFrame({
        "candle_datetime": dates,
        "open_price": open_p,
        "high_price": high,
        "low_price": low,
        "close_price": price,
        "volume": vol,
    })

    # Mock technical features
    close_s = df_prices["close_price"]
    ema20 = close_s.ewm(span=20, adjust=False).mean()
    ema50 = close_s.ewm(span=50, adjust=False).mean()
    ema200 = close_s.ewm(span=200, adjust=False).mean()

    df_features = pd.DataFrame({
        "feature_datetime": dates,
        "price_vs_ema20": (close_s / ema20) - 1.0,
        "price_vs_ema50": (close_s / ema50) - 1.0,
        "price_vs_ema200": (close_s / ema200) - 1.0,
        "ema20_vs_ema50": (ema20 / ema50) - 1.0,
        "ema50_vs_ema200": (ema50 / ema200) - 1.0,
        "return_5d": close_s.pct_change(5),
        "return_20d": close_s.pct_change(20),
        "return_60d": close_s.pct_change(60),
        "rsi_14": pd.Series(np.random.uniform(35, 75, n)),
        "macd_histogram": pd.Series(np.random.normal(2.0, 5.0, n)),
        "atr_pct": pd.Series(np.random.uniform(0.015, 0.035, n)),
        "volatility_20d": pd.Series(np.random.uniform(0.15, 0.30, n)),
        "drawdown_252d": pd.Series(np.random.uniform(-0.15, 0.0, n)),
        "volume_ratio_20d": pd.Series(np.random.uniform(0.8, 1.8, n)),
    })

    return df_prices, df_features


def test_schema_serialization():
    sec = SecurityInfo(
        symbol="TEST",
        company_name="Test Corp",
        company_id=1,
        analysis_timestamp=datetime(2026, 1, 1, 10, 0),
        data_start_date=date(2024, 1, 1),
        data_end_date=date(2026, 1, 1),
        last_close_price=1500.0,
    )
    d = sec.to_dict()
    assert d["symbol"] == "TEST"
    assert d["last_close_price"] == 1500.0
    assert "analysis_timestamp" in d


def test_deterministic_analyzer():
    df_prices, df_features = _generate_mock_data(100)
    tech_state, ind_evidence = DeterministicTechnicalAnalyzer.analyze(df_features, df_prices)

    assert tech_state.trend_state in ["Strong Uptrend", "Weak Uptrend", "Rangebound / Consolidation", "Weak Downtrend", "Strong Downtrend"]
    assert ind_evidence.rsi_14 is not None
    assert ind_evidence.ema_stack_order is not None


def test_market_structure_analyzer():
    df_prices, _ = _generate_mock_data(100)
    structure = MarketStructureAnalyzer.analyze(df_prices, lookback_candles=80)

    assert structure.key_swing_high is not None
    assert structure.key_swing_low is not None
    assert structure.key_swing_high >= structure.key_swing_low
    assert len(structure.support_zones) >= 0


def test_pattern_relationship_model():
    df_prices, df_features = _generate_mock_data(150)
    res = PatternRelationshipModel.analyze(df_features, df_prices, sequence_len=10, top_k=5)

    assert 0.0 <= res.probability_upward_20d <= 1.0
    assert 0.0 <= res.probability_downward_20d <= 1.0
    assert np.isclose(res.probability_upward_20d + res.probability_downward_20d, 1.0)
    assert res.detected_configuration != ""


def test_forecaster_forecasting():
    df_prices, _ = _generate_mock_data(100)
    engine = GBMBaselineForecaster(sample_count=10)
    forecast = engine.forecast(df_prices, horizon_days=15)

    assert forecast.forecast_horizon_days == 15
    assert len(forecast.forecast_path) == 15
    assert forecast.current_price > 0
    assert forecast.lower_bound_terminal_10th <= forecast.upper_bound_terminal_90th
    assert 0.0 <= forecast.uncertainty_score <= 1.0
