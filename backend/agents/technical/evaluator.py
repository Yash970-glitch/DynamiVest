"""
Forecast Evaluator & Verification Engine

Evaluates technical forecasts against realized future price action:
- Computes trajectory errors (MAE, RMSE, MAPE)
- Evaluates directional correctness (Hit Rate)
- Verifies prediction interval coverage (10th/90th calibration)
- Simulates trading strategy returns based on technical bias
- Persists forecast evaluations into technical_forecast_evaluations table
"""

import json
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
import numpy as np

from backend.database.connection import get_connection
from backend.agents.technical.schema import (
    KronosForecast,
    TechnicalAnalysisReport,
)


class ForecastEvaluator:
    """
    Evaluates forecasted trajectories against realized historical/live prices.
    """

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self._connection = connection

    @property
    def connection(self):
        if self._connection is None:
            self._connection = get_connection()
        return self._connection

    def evaluate_forecast(
        self,
        report: TechnicalAnalysisReport,
        df_future_prices: pd.DataFrame,
    ) -> Dict[str, Any]:
        """
        Evaluate a TechnicalAnalysisReport against future realized price data.
        df_future_prices must contain 'candle_datetime' and 'close_price' for the horizon window.
        """
        kf = report.kronos_forecast
        sec = report.security_info
        base_price = sec.last_close_price
        pred_terminal = kf.projected_price_terminal
        pred_return_pct = kf.expected_forward_return_pct
        lower_bound = kf.lower_bound_terminal_10th
        upper_bound = kf.upper_bound_terminal_90th

        if df_future_prices.empty:
            return {
                "status": "pending",
                "message": "Future price data not yet available for evaluation.",
            }

        # Match steps with realized closes
        horizon = kf.forecast_horizon_days
        actual_closes = df_future_prices["close_price"].astype(float).values[:horizon]
        actual_dates = [str(d)[:10] for d in df_future_prices["candle_datetime"].values[:horizon]]

        if len(actual_closes) == 0:
            return {"status": "pending", "message": "No future closes found."}

        realized_terminal = float(actual_closes[-1])
        realized_return_pct = ((realized_terminal - base_price) / base_price) * 100.0
        realized_date = actual_dates[-1]

        # 1. Directional Correctness
        # Correct if predicted and realized return have the same sign (or neutral within +-0.5%)
        if abs(pred_return_pct) < 0.50:
            directional_correct = abs(realized_return_pct) < 2.0
        else:
            directional_correct = (pred_return_pct * realized_return_pct) > 0

        # 2. Trajectory Error Metrics (MAE, RMSE, MAPE)
        pred_path_closes = [pt.predicted_close for pt in kf.forecast_path[: len(actual_closes)]]
        errors = np.array(pred_path_closes) - np.array(actual_closes)

        mae = float(np.mean(np.abs(errors)))
        rmse = float(np.sqrt(np.mean(errors**2)))
        mape_pct = float(np.mean(np.abs(errors / actual_closes))) * 100.0

        # 3. Interval Coverage (Did realized price stay between 10th and 90th percentile?)
        interval_covered = bool(lower_bound <= realized_terminal <= upper_bound)

        # 4. Strategy Return Simulation
        bias = report.synthesis.overall_technical_bias
        if "Bullish" in bias:
            pos_weight = 1.0
        elif "Bearish" in bias:
            pos_weight = -0.5  # Defensive / hedged or cash
        else:
            pos_weight = 0.0  # Cash in neutral / mixed regimes

        simulated_pnl = pos_weight * realized_return_pct

        return {
            "status": "evaluated",
            "symbol": sec.symbol,
            "forecast_date": sec.data_end_date.isoformat(),
            "realized_date": realized_date,
            "base_price": round(base_price, 2),
            "predicted_terminal_price": round(pred_terminal, 2),
            "predicted_return_pct": round(pred_return_pct, 2),
            "realized_terminal_price": round(realized_terminal, 2),
            "realized_return_pct": round(realized_return_pct, 2),
            "lower_bound_10th": round(lower_bound, 2),
            "upper_bound_90th": round(upper_bound, 2),
            "directional_correct": directional_correct,
            "path_mae": round(mae, 2),
            "path_rmse": round(rmse, 2),
            "path_mape_pct": round(mape_pct, 2),
            "interval_covered": interval_covered,
            "simulated_pnl_pct": round(simulated_pnl, 2),
            "technical_bias": bias,
            "uncertainty_score": kf.uncertainty_score,
        }

    def log_and_save_forecast(
        self,
        report: TechnicalAnalysisReport,
        eval_result: Optional[Dict[str, Any]] = None,
    ) -> int:
        """
        Insert or update forecast evaluation in technical_forecast_evaluations table.
        """
        sec = report.security_info
        kf = report.kronos_forecast
        pat = report.pattern_relationship
        syn = report.synthesis

        pred_path_json = json.dumps([p.to_dict() for p in kf.forecast_path])
        realized_path_json = json.dumps(eval_result.get("realized_path", [])) if eval_result else None

        cursor = self.connection.cursor()
        try:
            query = """
                INSERT INTO technical_forecast_evaluations (
                    company_id, symbol, timeframe, forecast_date, horizon_days,
                    base_price, predicted_terminal_price, predicted_return_pct,
                    lower_bound_10th, upper_bound_90th, uncertainty_score,
                    technical_bias, pattern_prob_up, pattern_expected_return,
                    predicted_path, realized_date, realized_terminal_price,
                    realized_return_pct, realized_path, directional_correct,
                    path_mae, path_rmse, path_mape_pct, interval_covered,
                    simulated_pnl_pct, evaluation_status, evaluated_at
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s
                )
                ON CONFLICT (company_id, forecast_date, horizon_days, timeframe)
                DO UPDATE SET
                    predicted_terminal_price = EXCLUDED.predicted_terminal_price,
                    predicted_return_pct = EXCLUDED.predicted_return_pct,
                    realized_date = EXCLUDED.realized_date,
                    realized_terminal_price = EXCLUDED.realized_terminal_price,
                    realized_return_pct = EXCLUDED.realized_return_pct,
                    directional_correct = EXCLUDED.directional_correct,
                    path_mae = EXCLUDED.path_mae,
                    path_rmse = EXCLUDED.path_rmse,
                    path_mape_pct = EXCLUDED.path_mape_pct,
                    interval_covered = EXCLUDED.interval_covered,
                    simulated_pnl_pct = EXCLUDED.simulated_pnl_pct,
                    evaluation_status = EXCLUDED.evaluation_status,
                    evaluated_at = EXCLUDED.evaluated_at
                RETURNING evaluation_id;
            """
            eval_status = eval_result.get("status", "pending") if eval_result else "pending"
            evaluated_at = datetime.now() if eval_status == "evaluated" else None

            cursor.execute(
                query,
                (
                    sec.company_id,
                    sec.symbol,
                    sec.timeframe,
                    sec.data_end_date,
                    kf.forecast_horizon_days,
                    sec.last_close_price,
                    kf.projected_price_terminal,
                    kf.expected_forward_return_pct,
                    kf.lower_bound_terminal_10th,
                    kf.upper_bound_terminal_90th,
                    kf.uncertainty_score,
                    syn.overall_technical_bias,
                    pat.probability_upward_20d,
                    pat.expected_return_20d,
                    pred_path_json,
                    eval_result.get("realized_date") if eval_result else None,
                    eval_result.get("realized_terminal_price") if eval_result else None,
                    eval_result.get("realized_return_pct") if eval_result else None,
                    realized_path_json,
                    eval_result.get("directional_correct") if eval_result else None,
                    eval_result.get("path_mae") if eval_result else None,
                    eval_result.get("path_rmse") if eval_result else None,
                    eval_result.get("path_mape_pct") if eval_result else None,
                    eval_result.get("interval_covered") if eval_result else None,
                    eval_result.get("simulated_pnl_pct") if eval_result else None,
                    eval_status,
                    evaluated_at,
                ),
            )
            row = cursor.fetchone()
            self.connection.commit()
            return row[0] if row else 0
        finally:
            cursor.close()

    def close(self):
        if not self._external_conn and self._connection:
            self._connection.close()
