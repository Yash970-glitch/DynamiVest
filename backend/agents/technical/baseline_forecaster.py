"""
GBM Baseline Price Forecaster

A transparent statistical baseline, not a neural model. It fits a geometric
Brownian motion to the last `max_context` daily log returns (drift clipped to a
plausible range, volatility floored and capped) and simulates `sample_count`
paths to produce a median path and a 10th to 90th percentile fan.

Earlier versions of this module were labelled "Kronos" although no Kronos model
was ever loaded. The output is now labelled for what it is.
"""

from typing import List, Optional
from datetime import timedelta
import pandas as pd
import numpy as np

from backend.agents.technical.schema import (
    PriceForecast,
    ForecastPathPoint,
)

MODEL_VERSION = "gbm-baseline-v1"
METHODOLOGY = (
    "Geometric Brownian motion fitted to trailing daily log returns "
    "(drift clipped to [-0.15%, +0.20%]/day, vol in [0.8%, 4.5%]/day); "
    "statistical baseline, not a trained model."
)


class GBMBaselineForecaster:
    """Monte Carlo GBM baseline producing a median path and percentile fan."""

    def __init__(
        self,
        temperature: float = 0.8,
        sample_count: int = 200,
        max_context: int = 512,
        seed: int = 42,
    ):
        self.temperature = temperature
        self.sample_count = sample_count
        self.max_context = max_context
        self.seed = seed

    def forecast(
        self,
        df_prices: pd.DataFrame,
        horizon_days: int = 21,
        temperature: Optional[float] = None,
        interval_multiplier: float = 1.0,
    ) -> PriceForecast:
        """
        Generate probabilistic future price path forecasts over horizon_days.
        Applies self-learning calibrated temperature and prediction interval multipliers.
        """
        if df_prices.empty or len(df_prices) < 10:
            return self._empty_forecast(horizon_days)

        eff_temp = temperature if temperature is not None else self.temperature

        # Ensure sorted candle data
        df = df_prices.sort_values("candle_datetime").reset_index(drop=True)
        closes = df["close_price"].astype(float).values
        dates = pd.to_datetime(df["candle_datetime"]).dt.date.values
        last_date = dates[-1]
        last_close = float(closes[-1])

        # Rolling parameters from lookback
        lookback = min(len(closes), self.max_context)
        recent_closes = closes[-lookback:]
        daily_returns = np.diff(np.log(recent_closes))
        hist_vol_daily = float(np.std(daily_returns)) if len(daily_returns) > 5 else 0.015
        hist_drift_daily = float(np.mean(daily_returns)) if len(daily_returns) > 5 else 0.0005

        # Bound drift to realistic market expectation (-0.1% to +0.15% daily)
        bounded_drift = np.clip(hist_drift_daily, -0.0015, 0.0020)
        vol_scaling = max(0.008, min(0.045, hist_vol_daily))

        # Generate future trading day dates (excluding weekends)
        future_dates: List[str] = []
        curr_dt = last_date
        while len(future_dates) < horizon_days:
            curr_dt += timedelta(days=1)
            # Skip weekends (Saturday=5, Sunday=6)
            if curr_dt.weekday() < 5:
                future_dates.append(curr_dt.isoformat())

        # Monte Carlo GBM paths. A local generator keeps results reproducible
        # without resetting the process-wide NumPy random state.
        rng = np.random.default_rng(self.seed)
        shocks = rng.standard_normal((self.sample_count, horizon_days)) * eff_temp
        log_paths = np.cumsum(bounded_drift + vol_scaling * shocks, axis=1)
        paths = np.maximum(last_close * np.exp(log_paths), last_close * 0.40)

        # Calculate Percentiles across the Trajectory Fan
        raw_p10 = np.percentile(paths, 10, axis=0)
        p50_path = np.percentile(paths, 50, axis=0)  # Median Path
        raw_p90 = np.percentile(paths, 90, axis=0)
        mean_path = np.mean(paths, axis=0)

        # Apply Calibrated Prediction Interval Multipliers (Self-Learning Calibration)
        p10_path = p50_path - ((p50_path - raw_p10) * interval_multiplier)
        p90_path = p50_path + ((raw_p90 - p50_path) * interval_multiplier)

        # Assemble Step-by-Step Path Points
        path_points: List[ForecastPathPoint] = []
        for step_idx in range(horizon_days):
            path_points.append(
                ForecastPathPoint(
                    step=step_idx + 1,
                    forecast_date=future_dates[step_idx],
                    predicted_close=round(float(mean_path[step_idx]), 2),
                    lower_bound_10th=round(float(p10_path[step_idx]), 2),
                    median_bound_50th=round(float(p50_path[step_idx]), 2),
                    upper_bound_90th=round(float(p90_path[step_idx]), 2),
                )
            )

        terminal_median = float(p50_path[-1])
        terminal_p10 = float(p10_path[-1])
        terminal_p90 = float(p90_path[-1])
        expected_ret_pct = ((terminal_median - last_close) / last_close) * 100.0

        # Uncertainty score: relative width of the 10th-90th band relative to current price
        band_width_pct = (terminal_p90 - terminal_p10) / last_close
        uncertainty_score = float(np.clip(band_width_pct / 0.40, 0.10, 1.0))

        return PriceForecast(
            model_version=MODEL_VERSION,
            methodology=METHODOLOGY,
            forecast_horizon_days=horizon_days,
            current_price=round(last_close, 2),
            projected_price_terminal=round(terminal_median, 2),
            expected_forward_return_pct=round(expected_ret_pct, 2),
            lower_bound_terminal_10th=round(terminal_p10, 2),
            upper_bound_terminal_90th=round(terminal_p90, 2),
            uncertainty_score=round(uncertainty_score, 2),
            forecast_path=path_points,
            sample_paths_count=self.sample_count,
        )

    def _empty_forecast(self, horizon_days: int) -> PriceForecast:
        return PriceForecast(
            model_version=f"{MODEL_VERSION}-insufficient-data",
            methodology="Insufficient price history; no forecast produced.",
            forecast_horizon_days=horizon_days,
            current_price=0.0,
            projected_price_terminal=0.0,
            expected_forward_return_pct=0.0,
            lower_bound_terminal_10th=0.0,
            upper_bound_terminal_90th=0.0,
            uncertainty_score=1.0,
            forecast_path=[],
            sample_paths_count=0,
        )
