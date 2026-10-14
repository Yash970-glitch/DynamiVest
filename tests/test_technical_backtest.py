"""
Unit Tests for Technical Agent Evaluator, Calibrator, and Backtest Engine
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
from backend.agents.technical.evaluator import ForecastEvaluator
from backend.agents.technical.calibration import SelfLearningCalibrator


def _create_mock_report():
    sec = SecurityInfo(
        symbol="MOCK",
        company_name="Mock Corp",
        company_id=1,
        analysis_timestamp=datetime(2026, 1, 1, 10, 0),
        data_start_date=date(2025, 1, 1),
        data_end_date=date(2026, 1, 1),
        last_close_price=100.0,
    )
    st = TechnicalState(
        trend_state="Strong Uptrend",
        market_structure="Higher Highs",
        momentum_regime="Strong Bullish",
        volatility_regime="Normal Volatility",
        volume_state="Normal Volume",
        drawdown_state="Near Peak",
    )
    ind = IndicatorEvidence(rsi_14=60.0)
    ms = SupportResistanceAnalysis()
    pat = PatternRelationshipAnalysis(
        detected_configuration="Bullish Continuation",
        probability_upward_20d=0.75,
        probability_downward_20d=0.25,
        expected_return_20d=0.05,
        median_return_20d=0.05,
        return_standard_deviation_20d=0.02,
        historical_match_count=10,
    )
    path_points = [
        ForecastPathPoint(
            step=i + 1,
            forecast_date=f"2026-01-{i+2:02d}",
            predicted_close=100.0 + (i * 0.5),
            lower_bound_10th=95.0,
            median_bound_50th=100.0 + (i * 0.5),
            upper_bound_90th=110.0,
        )
        for i in range(5)
    ]
    kf = PriceForecast(
        forecast_horizon_days=5,
        current_price=100.0,
        projected_price_terminal=102.5,
        expected_forward_return_pct=2.5,
        lower_bound_terminal_10th=95.0,
        upper_bound_terminal_90th=110.0,
        uncertainty_score=0.30,
        forecast_path=path_points,
    )
    syn = TechnicalSynthesis(
        headline_condition="Uptrend",
        overall_technical_bias="Strongly Bullish",
    )
    cd = ChartDataSeries()

    return TechnicalAnalysisReport(
        security_info=sec,
        technical_state=st,
        indicator_evidence=ind,
        market_structure=ms,
        pattern_relationship=pat,
        price_forecast=kf,
        synthesis=syn,
        chart_data=cd,
    )


def test_forecast_evaluator():
    report = _create_mock_report()
    df_future = pd.DataFrame({
        "candle_datetime": pd.date_range("2026-01-02", periods=5, freq="D"),
        "close_price": [100.5, 101.0, 101.8, 102.2, 103.0],
    })

    evaluator = ForecastEvaluator(connection=None)
    res = evaluator.evaluate_forecast(report, df_future)

    assert res["status"] == "evaluated"
    assert res["directional_correct"] is True  # Both predicted and actual positive
    assert res["interval_covered"] is True    # 103.0 is inside [95.0, 110.0]
    assert res["path_mae"] > 0
    assert res["path_rmse"] > 0
    assert res["simulated_pnl_pct"] == res["realized_return_pct"]  # 1.0 weight for bullish


def test_self_learning_calibrator():
    eval_records = [
        {
            "directional_correct": True,
            "path_mae": 2.5,
            "path_rmse": 3.0,
            "path_mape_pct": 2.5,
            "interval_covered": True,
            "uncertainty_score": 0.25,
            "simulated_pnl_pct": 3.0,
            "predicted_return_pct": 2.5,
            "realized_return_pct": 3.0,
        }
        for _ in range(20)
    ]
    df_eval = pd.DataFrame(eval_records)
    cal_res = SelfLearningCalibrator.calibrate_from_dataframe(df_eval)

    assert cal_res["is_calibrated"] is True
    assert cal_res["empirical_hit_rate"] == 100.0
    assert cal_res["empirical_coverage_rate"] == 100.0
    assert 0.5 <= cal_res["temperature"] <= 1.5
    assert 0.75 <= cal_res["interval_multiplier"] <= 1.40
