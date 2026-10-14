"""
Technical Analysis Agent Walk-Forward Backtesting & Self-Learning CLI

Runs an empirical backtest of the Technical Analysis Agent and baseline forecasting
across historical market data with strict zero lookahead:
- Computes directional hit rate, MAE, RMSE, MAPE
- Evaluates prediction interval coverage
- Compares simulated bias strategy vs Buy & Hold benchmark
- Displays active self-learning calibration profile
"""

import sys
from pathlib import Path
import argparse

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agents.technical.backtest import TechnicalBacktestEngine


def run_backtest_cli(symbol: str = "TCS", horizon: int = 21, step: int = 10):
    engine = TechnicalBacktestEngine()
    try:
        print("=" * 85)
        print(f"RUNNING WALK-FORWARD TECHNICAL AGENT BACKTEST FOR: {symbol.upper()}")
        print(f"Parameters: Horizon = {horizon} Days | Step Interval = {step} Days (Strict Zero Lookahead)")
        print("=" * 85)

        res = engine.run_backtest(
            symbol=symbol,
            horizon_days=horizon,
            step_days=step,
            min_lookback_candles=200,
            persist_to_db=True,
        )

        m = res["metrics"]
        s = res["strategy_simulation"]
        cal = res["self_learning_calibration"]

        print(f"Company                 : {res['company_name']} ({res['symbol']})")
        print(f"Backtest Date Range     : {res['backtest_range']}")
        print(f"Total Historical Candles: {res['total_candles_analyzed']} bars")
        print(f"Walk-Forward Forecasts  : {res['total_forecast_evaluations']} independent 21-day evaluations")
        print("-" * 85)

        # 1. Forecasting Accuracy Metrics
        print("\n1. BASELINE FORECAST & PATTERN ACCURACY")
        print("-" * 85)
        print(f"Directional Hit Rate    : {m['directional_hit_rate_pct']:.2f}%  (P(Up) / P(Down) correctness)")
        print(f"10th-90th Band Coverage : {m['prediction_interval_coverage_pct']:.2f}%  (Target: ~80.0%)")
        print(f"Mean Path Error (MAE)   : ₹{m['mean_path_mae']:,.2f}")
        print(f"Root Mean Squared (RMSE): ₹{m['mean_path_rmse']:,.2f}")
        print(f"Mean Percentage Error   : {m['mean_path_mape_pct']:.2f}% (MAPE)")

        # 2. Strategy Simulation
        print("\n2. SIMULATED TECHNICAL BIAS STRATEGY PERFORMANCE")
        print("-" * 85)
        print(f"Strategy Cumulative PnL : {s['strategy_cumulative_return_pct']:+.2f}%")
        print(f"Buy & Hold Benchmark    : {s['buy_and_hold_return_pct']:+.2f}%")
        print(f"Strategy Win Rate       : {s['strategy_win_rate_pct']:.2f}%")
        print(f"Strategy Sharpe Ratio   : {s['strategy_sharpe_ratio']:.2f}")
        print(f"Strategy Max Drawdown   : {s['strategy_max_drawdown_pct']:.2f}%")

        # 3. Active Self-Learning & Calibration
        print("\n3. ACTIVE SELF-LEARNING & PARAMETER CALIBRATION")
        print("-" * 85)
        print(f"Self-Learning Status    : {cal.get('calibration_status')}")
        print(f"Calibrated Temperature  : T = {cal.get('temperature')} (Adaptive volatility adjustment)")
        print(f"Interval Multiplier     : {cal.get('interval_multiplier')}x (Tuned for 80% empirical envelope)")
        print(f"Empirical Hit Rate      : {cal.get('empirical_hit_rate')}% across {cal.get('sample_size')} logged evaluations")

        # 4. Recent Evaluations Sample
        print("\n4. RECENT WALK-FORWARD EVALUATION SAMPLES")
        print("-" * 85)
        print(f"{'Forecast Date':<14} | {'Base Price':<11} | {'Pred Ret':<10} | {'Realized Ret':<13} | {'Hit?':<6} | {'Covered?':<9} | {'Bias'}")
        print("-" * 85)
        for ev in res["recent_evaluations_sample"]:
            f_dt = ev["forecast_date"]
            bp = f"₹{ev['base_price']:,.2f}"
            p_ret = f"{ev['predicted_return_pct']:+.2f}%"
            r_ret = f"{ev['realized_return_pct']:+.2f}%"
            hit = "✓ Yes" if ev["directional_correct"] else "✗ No"
            cov = "✓ Yes" if ev["interval_covered"] else "✗ No"
            bias = ev["technical_bias"]
            print(f"{f_dt:<14} | {bp:<11} | {p_ret:<10} | {r_ret:<13} | {hit:<6} | {cov:<9} | {bias}")

        print("\n" + "=" * 85)
        print("✓ Walk-forward backtesting and self-learning evaluation completed successfully.")
        print("=" * 85)

    finally:
        engine.close()


def main():
    parser = argparse.ArgumentParser(description="DynamiVest Technical Agent Backtesting & Self-Learning CLI")
    parser.add_argument("symbol", nargs="?", default="TCS", help="Stock ticker (e.g. TCS, RELIANCE, INFY)")
    parser.add_argument("--horizon", type=int, default=21, help="Forecast horizon in days (default: 21)")
    parser.add_argument("--step", type=int, default=10, help="Step interval between evaluations (default: 10)")
    args = parser.parse_args()

    run_backtest_cli(symbol=args.symbol, horizon=args.horizon, step=args.step)


if __name__ == "__main__":
    main()
