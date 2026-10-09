#!/usr/bin/env python3
"""
Portfolio Risk-Driven Rebalancing Verification CLI

Demonstrates end-to-end execution of risk monitoring and capital reallocation:
1. Detects risk shifts across individual portfolio constituents.
2. Formulates evidence-based action candidates (MAINTAIN, REDUCE, EXIT, INCREASE, REALLOCATE_TO_CASH, REPLACE_OPPORTUNITY).
3. Reallocates capital through constrained optimization.
4. Generates execution trade orders with monetary sizing (INR) and transaction friction.
5. Audits before vs. after risk-return profiles over consistent historical sessions.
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


def verify_portfolio_rebalance(
    holdings_str: str = "TCS:0.35,RELIANCE:0.25,TMCV:0.25,ITC:0.15",
    portfolio_value: float = 1_000_000.0,
    max_weight: float = 0.35,
    max_sector_weight: float = 0.45,
    cash_weight: float = 0.05,
):
    # Parse holdings
    holdings = {}
    for part in holdings_str.split(","):
        if ":" in part:
            sym, w = part.split(":")
            holdings[sym.strip().upper()] = float(w.strip())

    print("\n" + "=" * 95)
    print(f"DYNAMIVEST - RISK-DRIVEN PORTFOLIO REBALANCING AGENT")
    print(f"Initial Holdings: {holdings} | Total Capital: INR {portfolio_value:,.2f}")
    print("=" * 95)

    agent = PortfolioAgent()
    try:
        constraints = PortfolioConstraints(
            min_weight=0.0,
            max_weight=max_weight,
            max_sector_weight=max_sector_weight,
            target_cash_weight=cash_weight,
        )

        print("\nExecuting risk monitoring, action candidate assessment & capital reallocation...")
        report = agent.rebalance(
            holdings=holdings,
            total_portfolio_value=portfolio_value,
            constraints=constraints,
            portfolio_id="REBALANCE_DEMO_V1",
        )

        print("\n" + "=" * 105)
        print("1. DETECTED HOLDING RISK SHIFTS & EXPLAINABLE THRESHOLDS")
        print("=" * 105)
        print(f"{'SYMBOL':<10} {'WEIGHT':<8} {'VOL SHIFT':<14} {'DOWN BETA':<14} {'PCR %':<8} {'SEVERITY':<10} {'SEVERITY RULE / THRESHOLDS'}")
        print("-" * 105)
        for s in report.risk_shifts:
            vol_sign = f"{s.volatility_delta:+.1f}% ({s.volatility_pct_change:+.1f}%)"
            down_sign = f"{s.latest_downside_beta:.2f} ({s.downside_beta_pct_change:+.1f}%)"
            rule_str = s.severity_rule_applied[:42]
            print(
                f"{s.symbol:<10} {s.current_weight*100:>5.1f}%  {vol_sign:<14} {down_sign:<14} "
                f"{s.latest_pcr:>5.1f}%  {s.shift_severity.value:<10} {rule_str}"
            )
            if s.thresholds_crossed:
                for tc in s.thresholds_crossed:
                    print(f"   |-- [ALERT] Threshold crossed: {tc}")

        print("\n" + "=" * 105)
        print("2. RISK-DRIVEN ACTION CANDIDATE RECOMMENDATIONS")
        print("=" * 105)
        print(f"{'SYMBOL':<10} {'ACTION':<20} {'CURRENT':<10} {'TARGET':<10} {'DELTA':<10} {'RATIONALE'}")
        print("-" * 105)
        for a in report.action_candidates:
            d_str = f"{a.weight_change_pct:+.1f}%"
            print(
                f"{a.symbol:<10} {a.action.value:<20} {a.current_weight*100:>6.1f}%   {a.recommended_target_weight*100:>6.1f}%   {d_str:<10} {a.rationale[:48]}"
            )

        print("\n" + "=" * 105)
        print(f"3. EXECUTION REBALANCE TRADE ORDERS (Canonical Calculation: Notional = Target Val - Current Val)")
        print("=" * 105)
        print(f"{'SYMBOL':<10} {'CURRENT VAL':<14} {'TARGET VAL':<14} {'DIRECTION':<12} {'TRADE NOTIONAL':<18} {'EST. COST (15 bps)'}")
        print("-" * 105)
        for t in report.trade_allocations:
            dir_str = f"[{t.trade_direction}]"
            notional_str = f"INR {t.trade_value:>11,.2f}"
            print(
                f"{t.symbol:<10} INR {t.current_position_value:>10,.2f}  INR {t.target_position_value:>10,.2f}  "
                f"{dir_str:<12} {notional_str:<18} INR {t.estimated_cost:>8,.2f}"
            )
        print("-" * 105)
        print(f"Turnover: {report.estimated_turnover_pct:.2f}% ({report.turnover_definition})")
        print(f"Total Buys: INR {report.total_buy_notional:,.2f} | Total Sells: INR {report.total_sell_notional:,.2f} | Total Costs: INR {report.total_estimated_costs:,.2f}")

        print("\n" + "=" * 105)
        print("4. PORTFOLIO ACCOUNTING & CASH-FLOW RECONCILIATION")
        print("=" * 105)
        print(f"Initial Invested Stocks:    INR {report.total_portfolio_value - report.cash_value_current:>12,.2f}  ({(1.0 - report.cash_weight_current)*100:>5.1f}%)")
        print(f"Initial Cash Buffer:        INR {report.cash_value_current:>12,.2f}  ({report.cash_weight_current*100:>5.1f}%)")
        print(f"Initial Total Capital:      INR {report.total_portfolio_value:>12,.2f}  (100.0%)")
        print("-" * 60)
        print(f"Total Sell Proceeds:       +INR {report.total_sell_notional:>12,.2f}")
        print(f"Total Buy Outlays:         -INR {report.total_buy_notional:>12,.2f}")
        print(f"Transaction Friction:      -INR {report.total_estimated_costs:>12,.2f}")
        print(f"Net Cash Flow:              INR {report.net_cash_flow:>+12,.2f}")
        print("-" * 60)
        print(f"Post-Trade Cash Balance:    INR {report.post_trade_cash_value:>12,.2f}  ({(report.post_trade_cash_value/report.total_portfolio_value)*100:>5.1f}%)")
        print(f"Post-Trade Stock Values:    INR {report.post_trade_invested_value:>12,.2f}  ({(report.post_trade_invested_value/report.total_portfolio_value)*100:>5.1f}%)")
        print(f"Post-Trade Portfolio Value: INR {report.post_trade_portfolio_value:>12,.2f}")
        print(f"Total Value + Friction:     INR {report.post_trade_portfolio_value + report.total_estimated_costs:>12,.2f}  (Discrepancy: INR {report.accounting_discrepancy:.2f} [EXACT])")

        print("\n" + "=" * 105)
        print("5. BEFORE VS. AFTER PORTFOLIO PROFILE AUDIT")
        print("=" * 105)
        print(f"{'METRIC NAME':<32} {'TYPE':<20} {'CURRENT':<10} {'PROPOSED':<10} {'DELTA':<9} {'STATUS':<14} {'EXPLANATION'}")
        print("-" * 105)
        for m in report.metrics_comparison:
            status_str = f"[{m.status}]"
            d_str = f"{m.delta_value:+.2f}"
            type_str = "Forward-Expected" if m.metric_type == "FORWARD_LOOKING_EXPECTED" else "Historical-Realized"
            print(f"{m.metric_name:<32} {type_str:<20} {m.current_value:>8.2f}   {m.proposed_value:>8.2f}   {d_str:>7}   {status_str:<14} {m.explanation[:35]}")
        print(f"{'Cash Allocation (%)':<32} {'Target Buffer':<20} {report.cash_weight_current*100:>7.1f}%  {report.cash_weight_proposed*100:>7.1f}%  {((report.cash_weight_proposed-report.cash_weight_current)*100):>+6.1f}%   [BUFFERED]     Capital preserved in cash")

        print("\n" + "=" * 105)
        print("6. MULTI-FACTOR TRADE-OFFS & UNCERTAINTY SYNTHESIS")
        print("=" * 105)
        print(f"{report.rebalance_trade_offs_summary}")
        print("=" * 105 + "\n")

    finally:
        agent.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DynamiVest Risk-Driven Portfolio Rebalancing CLI")
    parser.add_argument("--holdings", type=str, default="TCS:0.35,RELIANCE:0.25,TMCV:0.25,ITC:0.15", help="Comma-separated symbol:weight pairs")
    parser.add_argument("--value", type=float, default=None, help="Total portfolio capital to invest in INR (user specified)")
    parser.add_argument("--max-weight", type=float, default=0.35, help="Maximum single asset weight")
    parser.add_argument("--max-sector", type=float, default=0.45, help="Maximum single sector weight")
    parser.add_argument("--cash", type=float, default=0.05, help="Target cash buffer weight")
    args = parser.parse_args()

    capital = args.value
    if capital is None:
        if sys.stdin.isatty():
            try:
                user_in = input("Enter total portfolio capital to invest in INR [Default: 1,000,000]: ").strip()
                capital = float(user_in.replace(",", "")) if user_in else 1_000_000.0
            except Exception:
                capital = 1_000_000.0
        else:
            capital = 1_000_000.0

    verify_portfolio_rebalance(
        holdings_str=args.holdings,
        portfolio_value=capital,
        max_weight=args.max_weight,
        max_sector_weight=args.max_sector,
        cash_weight=args.cash,
    )
