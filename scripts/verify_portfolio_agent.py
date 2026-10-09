#!/usr/bin/env python3
"""
Portfolio Construction & Evaluation Agent Verification CLI

Demonstrates end-to-end execution of the Portfolio Agent:
1. Portfolio Construction:
   - Candidate universe resolution & Risk & Reward evidence consumption
   - Annualized covariance estimation from historical price history
   - Constrained optimization (Max Sharpe, Min Volatility, Risk Parity, Equal Weight)
   - Real-world constraints (position bounds, sector concentration limits, cash buffer)
   - Rebalance trade delta calculation
2. Portfolio Evaluation:
   - Realized performance audit vs NIFTY 50 benchmark
   - Beta, Tracking Error, and Information Ratio
   - Sharpe, Sortino, Calmar efficiency ratios
   - Tail risk (Historical 1D VaR 95/99% and CVaR 95/99%)
   - Percentage Contribution to Risk (PCR) decomposition
"""

import os
import sys
import argparse
from pathlib import Path

# Add project root and auto-re-exec with virtual environment python if needed
PROJECT_ROOT = Path(__file__).resolve().parent.parent
venv_python = PROJECT_ROOT / ".venv" / "bin" / "python"
if venv_python.exists() and sys.executable != str(venv_python):
    os.execv(str(venv_python), [str(venv_python)] + sys.argv)

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agents.portfolio.agent import PortfolioAgent
from backend.agents.portfolio.schema import PortfolioConstraints


def verify_portfolio_agent(
    universe_str: str = "TCS,RELIANCE,INFY,HDFCBANK,ITC",
    objective: str = "MAX_SHARPE",
    max_weight: float = 0.35,
    max_sector_weight: float = 0.45,
    cash_weight: float = 0.0,
):
    universe = [s.strip().upper() for s in universe_str.split(",") if s.strip()]
    print("\n" + "=" * 90)
    print(f"DYNAMIVEST — PORTFOLIO CONSTRUCTION & EVALUATION AGENT")
    print(f"Universe: {', '.join(universe)} | Objective: {objective.upper()}")
    print("=" * 90)

    agent = PortfolioAgent()
    try:
        constraints = PortfolioConstraints(
            min_weight=0.0,
            max_weight=max_weight,
            max_sector_weight=max_sector_weight,
            target_cash_weight=cash_weight,
        )

        print("\n⏳ [1/2] Constructing optimal portfolio allocation...")
        construction_report = agent.construct(
            universe=universe,
            objective=objective,
            constraints=constraints,
            portfolio_id="VERIFY_OPTIMIZED_V1",
        )

        print("\n" + "=" * 90)
        print("PORTFOLIO CONSTRUCTION SUMMARY")
        print("=" * 90)
        print(f"Portfolio ID        : {construction_report.portfolio_id}")
        print(f"As of Date          : {construction_report.as_of_date}")
        print(f"Target Objective    : {construction_report.objective}")
        print(f"Benchmark Symbol    : {construction_report.benchmark_symbol}")
        print(f"Risk-Free Rate (Rf) : {construction_report.risk_free_rate}% (RBI 10Y G-Sec)")
        print(f"Expected Annual Ret : {construction_report.expected_annual_return}%")
        print(f"Expected Volatility : {construction_report.expected_annual_volatility}%")
        print(f"Expected Sharpe     : {construction_report.expected_sharpe_ratio:.2f}")
        print(f"Effective Constituents (ENC): {construction_report.effective_number_of_assets:.2f} assets")
        print(f"Herfindahl Index (HHI)      : {construction_report.herfindahl_index:.4f}")

        print("\n--- RECOMMENDED CONSTITUENT ALLOCATIONS ---")
        print(f"{'SYMBOL':<10} {'COMPANY NAME':<24} {'SECTOR':<18} {'WEIGHT':<8} {'E[R]':<8} {'VOL':<8} {'BETA':<6} {'PCR %':<8}")
        print("-" * 90)
        for a in construction_report.allocations:
            print(
                f"{a.symbol:<10} {a.company_name[:22]:<24} {a.sector_name[:16]:<18} "
                f"{a.target_weight*100:>5.1f}%  {a.expected_return_12m:>5.1f}%  {a.annualized_volatility:>5.1f}%  "
                f"{a.beta_nifty50:>4.2f}  {a.percentage_risk_contribution:>5.1f}%"
            )

        print("\n--- SECTOR ALLOCATION BREAKDOWN ---")
        for sec, w in sorted(construction_report.sector_allocations.items(), key=lambda x: x[1], reverse=True):
            bar = "█" * int(w * 40)
            print(f"  {sec:<22} : {w*100:>5.1f}% {bar}")

        print("\n--- ALTERNATIVE OPTIMIZATION COMPARISON ---")
        print(f"{'OBJECTIVE':<16} {'EXP RETURN':<12} {'EXP VOL':<10} {'SHARPE':<8} {'DIV RATIO':<10}")
        print("-" * 60)
        for alt in construction_report.alternatives_comparison:
            print(
                f"{alt.objective:<16} {alt.expected_return:>9.2f}% {alt.expected_volatility:>8.2f}% "
                f"{alt.sharpe_ratio:>7.2f} {alt.diversification_ratio:>9.2f}"
            )

        # 2. Historical Evaluation Audit of Recommended Weights
        print("\n" + "=" * 90)
        print("⏳ [2/2] Running backward-looking historical portfolio audit (252 sessions)...")
        holdings_weights = {a.symbol: a.target_weight for a in construction_report.allocations if a.target_weight > 0}
        eval_report = agent.evaluate(
            holdings=holdings_weights,
            portfolio_id=construction_report.portfolio_id,
        )

        print("\n" + "=" * 90)
        print("HISTORICAL PERFORMANCE & TAIL RISK AUDIT")
        print("=" * 90)
        print(f"Observation Window     : {eval_report.observation_sessions} trading sessions")
        print(f"Portfolio Annual Return: Arithmetic: {eval_report.historical_annual_return}% | Compound (CAGR): {eval_report.cagr_annual_return}%")
        print(f"Benchmark Annual Return: Arithmetic: {eval_report.benchmark_annual_return}% | Compound (CAGR): {eval_report.benchmark_cagr_annual_return}% ({eval_report.benchmark_symbol})")
        print(f"Excess Annual Return   : {eval_report.excess_annual_return}%")
        print(f"Portfolio Volatility   : {eval_report.annualized_volatility}% (Benchmark Vol: {eval_report.benchmark_volatility}%)")
        print(f"Systematic Beta        : {eval_report.beta_nifty50:.2f}")
        print(f"Tracking Error         : {eval_report.tracking_error}%")
        print(f"Information Ratio      : {eval_report.information_ratio:.2f}")
        print(f"Sharpe Ratio           : {eval_report.sharpe_ratio:.2f}")
        print(f"Sortino Ratio          : {eval_report.sortino_ratio:.2f} (Downside relative to Rf)")
        print(f"Calmar Ratio           : {eval_report.calmar_ratio:.2f}")
        print(f"Maximum Drawdown       : -{eval_report.max_drawdown}% (Current Drawdown: -{eval_report.current_drawdown}%)")
        print(f"Historical 1D VaR      : 95%: -{eval_report.var_95_1d}% | 99%: -{eval_report.var_99_1d}%")
        print(f"Historical 1D CVaR     : 95%: -{eval_report.cvar_95_1d}% | 99%: -{eval_report.cvar_99_1d}%")

        print("\n--- TOP CONSTITUENT RISK & RETURN ATTRIBUTIONS ---")
        print("Top Return Contributors:")
        for c in eval_report.top_contributors_to_return[:3]:
            print(f"  • {c['symbol']:<10}: {c['return_contribution_pct']:>5.2f}% return contribution (Weight: {c['weight']*100:.1f}%)")
        print("Top Risk Contributors (PCR):")
        for r in eval_report.top_contributors_to_risk[:3]:
            print(f"  • {r['symbol']:<10}: {r['risk_contribution_pct']:>5.2f}% of portfolio risk (Weight: {r['weight']*100:.1f}%)")

        print("\n" + "=" * 90)
        print("✅ PORTFOLIO AGENT VERIFICATION COMPLETE")
        print("=" * 90 + "\n")

    finally:
        agent.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DynamiVest Portfolio Construction & Evaluation Agent CLI")
    parser.add_argument("--universe", type=str, default="TCS,RELIANCE,INFY,HDFCBANK,ITC", help="Comma-separated stock symbols")
    parser.add_argument("--objective", type=str, default="MAX_SHARPE", choices=["MAX_SHARPE", "MIN_VOLATILITY", "RISK_PARITY", "EQUAL_WEIGHT"])
    parser.add_argument("--max-weight", type=float, default=0.35, help="Maximum single asset weight")
    parser.add_argument("--max-sector", type=float, default=0.45, help="Maximum single sector weight")
    parser.add_argument("--cash", type=float, default=0.0, help="Target cash buffer weight")
    args = parser.parse_args()

    verify_portfolio_agent(
        universe_str=args.universe,
        objective=args.objective,
        max_weight=args.max_weight,
        max_sector_weight=args.max_sector,
        cash_weight=args.cash,
    )
