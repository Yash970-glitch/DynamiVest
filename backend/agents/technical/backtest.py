"""
Technical Analysis Agent Walk-Forward Backtesting Engine

Simulates historical performance of the Technical Analysis Agent & Kronos forecasting:
- Strict zero-lookahead walk-forward simulation
- Step-by-step historical forecast evaluation (21-day rolling windows)
- Evaluates directional hit rate, trajectory error (MAE, RMSE, MAPE), and interval coverage
- Backtests technical bias trading strategy vs Buy & Hold benchmark
- Integrates self-learning evaluation and calibration metrics
"""

from typing import Dict, Any, List, Optional
import pandas as pd
import numpy as np

from backend.database.connection import get_connection
from backend.agents.technical.agent import TechnicalAnalysisAgent
from backend.agents.technical.deterministic import DeterministicTechnicalAnalyzer
from backend.agents.technical.market_structure import MarketStructureAnalyzer
from backend.agents.technical.pattern_model import PatternRelationshipModel
from backend.agents.technical.evaluator import ForecastEvaluator
from backend.agents.technical.calibration import SelfLearningCalibrator
from backend.agents.technical.schema import SecurityInfo, TechnicalAnalysisReport


class TechnicalBacktestEngine:
    """
    Walk-forward backtesting framework for Technical Analysis Agent.
    """

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()
        self.agent = TechnicalAnalysisAgent(connection=self.connection)
        self.evaluator = ForecastEvaluator(connection=self.connection)

    def run_backtest(
        self,
        symbol: str,
        horizon_days: int = 21,
        step_days: int = 10,
        min_lookback_candles: int = 200,
        persist_to_db: bool = True,
    ) -> Dict[str, Any]:
        """
        Run a walk-forward backtest for a company symbol.
        """
        clean_sym = symbol.strip().upper()
        cursor = self.connection.cursor()
        try:
            # 1. Resolve Company
            cursor.execute(
                """
                SELECT company_id, symbol, company_name
                FROM companies
                WHERE UPPER(symbol) = %s
                   OR symbol ILIKE %s
                   OR company_name ILIKE %s
                LIMIT 1;
                """,
                (clean_sym, f"%{clean_sym}%", f"%{clean_sym}%"),
            )
            company_row = cursor.fetchone()
            if not company_row:
                raise ValueError(f"Company '{symbol}' not found in database.")

            company_id, resolved_symbol, company_name = company_row

            # 2. Fetch Full Historical Data
            cursor.execute(
                """
                SELECT candle_datetime, open_price, high_price, low_price, close_price, volume
                FROM price_history
                WHERE company_id = %s AND timeframe = '1d'
                ORDER BY candle_datetime ASC;
                """,
                (company_id,),
            )
            price_rows = cursor.fetchall()
            if not price_rows or len(price_rows) < (min_lookback_candles + horizon_days):
                raise ValueError(f"Insufficient price history for '{symbol}'. Need at least {min_lookback_candles + horizon_days} candles.")

            df_prices = pd.DataFrame(
                price_rows,
                columns=["candle_datetime", "open_price", "high_price", "low_price", "close_price", "volume"],
            )

            cursor.execute(
                """
                SELECT *
                FROM technical_features
                WHERE company_id = %s AND timeframe = '1d'
                ORDER BY feature_datetime ASC;
                """,
                (company_id,),
            )
            feat_cols = [desc[0] for desc in cursor.description]
            feat_rows = cursor.fetchall()
            df_features = pd.DataFrame(feat_rows, columns=feat_cols) if feat_rows else pd.DataFrame()

        finally:
            cursor.close()

        total_candles = len(df_prices)
        evaluations: List[Dict[str, Any]] = []

        # 3. Walk-Forward Simulation Loop
        start_idx = min_lookback_candles
        end_idx = total_candles - horizon_days

        for t_0 in range(start_idx, end_idx, step_days):
            # Strict slice: zero lookahead
            hist_prices = df_prices.iloc[: t_0 + 1].copy().reset_index(drop=True)
            hist_features = df_features.iloc[: t_0 + 1].copy().reset_index(drop=True) if not df_features.empty else pd.DataFrame()
            future_prices = df_prices.iloc[t_0 + 1 : t_0 + 1 + horizon_days].copy().reset_index(drop=True)

            if len(future_prices) < horizon_days:
                continue

            # Run analytical pipeline at point t_0
            tech_state, ind_evidence = DeterministicTechnicalAnalyzer.analyze(hist_features, hist_prices)
            structure = MarketStructureAnalyzer.analyze(hist_prices, lookback_candles=126)
            pattern_res = PatternRelationshipModel.analyze(hist_features, hist_prices, sequence_len=10, top_k=15)
            kronos_res = self.agent.kronos_engine.forecast(hist_prices, horizon_days=horizon_days)

            synthesis = self.agent._synthesize_evidence(
                tech_state=tech_state,
                ind_evidence=ind_evidence,
                structure=structure,
                pattern_res=pattern_res,
                kronos_res=kronos_res,
            )

            chart_data = self.agent._build_chart_data(hist_prices, hist_features, structure, kronos_res)

            last_close = float(hist_prices["close_price"].iloc[-1])
            start_date = pd.to_datetime(hist_prices["candle_datetime"].iloc[0]).date()
            end_date = pd.to_datetime(hist_prices["candle_datetime"].iloc[-1]).date()

            sec_info = SecurityInfo(
                symbol=resolved_symbol,
                company_name=company_name,
                company_id=company_id,
                timeframe="1d",
                analysis_timestamp=pd.to_datetime(hist_prices["candle_datetime"].iloc[-1]).to_pydatetime(),
                data_start_date=start_date,
                data_end_date=end_date,
                last_close_price=round(last_close, 2),
            )

            report = TechnicalAnalysisReport(
                security_info=sec_info,
                technical_state=tech_state,
                indicator_evidence=ind_evidence,
                market_structure=structure,
                pattern_relationship=pattern_res,
                kronos_forecast=kronos_res,
                synthesis=synthesis,
                chart_data=chart_data,
            )

            # Evaluate against realized future prices
            eval_res = self.evaluator.evaluate_forecast(report, future_prices)
            if eval_res.get("status") == "evaluated":
                evaluations.append(eval_res)
                if persist_to_db:
                    self.evaluator.log_and_save_forecast(report, eval_res)

        if not evaluations:
            raise ValueError("No evaluations could be generated during backtest.")

        # 4. Compute Aggregate Metrics
        df_res = pd.DataFrame(evaluations)
        total_forecasts = len(df_res)
        hit_rate = float(df_res["directional_correct"].astype(bool).mean()) * 100.0
        coverage_rate = float(df_res["interval_covered"].astype(bool).mean()) * 100.0
        mean_mae = float(df_res["path_mae"].mean())
        mean_rmse = float(df_res["path_rmse"].mean())
        mean_mape = float(df_res["path_mape_pct"].mean())

        # Strategy Performance
        pnl_series = df_res["simulated_pnl_pct"].values / 100.0
        realized_returns = df_res["realized_return_pct"].values / 100.0

        # Cumulative compounding return
        strat_cum_return = float(np.prod(1.0 + pnl_series) - 1.0) * 100.0
        bh_cum_return = float(np.prod(1.0 + realized_returns) - 1.0) * 100.0

        # Strategy metrics
        win_count = np.sum(pnl_series > 0)
        strat_win_rate = float(win_count / total_forecasts) * 100.0 if total_forecasts > 0 else 0.0

        std_pnl = np.std(pnl_series)
        sharpe_ratio = float((np.mean(pnl_series) / std_pnl) * np.sqrt(252 / horizon_days)) if std_pnl > 0 else 0.0

        # Max Drawdown of Strategy
        equity_curve = np.cumprod(1.0 + pnl_series)
        peak = np.maximum.accumulate(equity_curve)
        drawdowns = (equity_curve - peak) / peak
        max_drawdown_pct = float(np.min(drawdowns)) * 100.0 if len(drawdowns) > 0 else 0.0

        # Self-Learning Calibration check
        calibrator = SelfLearningCalibrator(connection=self.connection)
        calibrated_params = calibrator.calibrate_from_dataframe(df_res)

        return {
            "symbol": resolved_symbol,
            "company_name": company_name,
            "backtest_range": f"{df_res['forecast_date'].iloc[0]} to {df_res['realized_date'].iloc[-1]}",
            "total_candles_analyzed": total_candles,
            "total_forecast_evaluations": total_forecasts,
            "forecast_horizon_days": horizon_days,
            "step_days": step_days,
            "metrics": {
                "directional_hit_rate_pct": round(hit_rate, 2),
                "prediction_interval_coverage_pct": round(coverage_rate, 2),
                "mean_path_mae": round(mean_mae, 2),
                "mean_path_rmse": round(mean_rmse, 2),
                "mean_path_mape_pct": round(mean_mape, 2),
            },
            "strategy_simulation": {
                "strategy_cumulative_return_pct": round(strat_cum_return, 2),
                "buy_and_hold_return_pct": round(bh_cum_return, 2),
                "strategy_win_rate_pct": round(strat_win_rate, 2),
                "strategy_sharpe_ratio": round(sharpe_ratio, 2),
                "strategy_max_drawdown_pct": round(max_drawdown_pct, 2),
            },
            "self_learning_calibration": calibrated_params,
            "recent_evaluations_sample": evaluations[-5:],
        }

    def close(self):
        if not self._external_conn and self.connection:
            self.connection.close()
