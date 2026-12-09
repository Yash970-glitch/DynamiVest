#!/usr/bin/env python3
"""
Verification Script for DynamiVest System-Wide Orchestrator & REST API

Executes end-to-end orchestration workflows:
1. Complete Single-Company Analysis (TCS)
2. Portfolio Construction with User-Specified Capital (INR 10,00,000)
3. Portfolio Historical & Tail-Risk Evaluation
4. Risk-Driven Portfolio Rebalance & Trade Reconciliation
5. REST API Endpoint Verification via TestClient
"""

import json
import logging
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from backend.api.main import app
from backend.orchestrator.service import OrchestrationService

logging.basicConfig(level=logging.WARNING, format="%(asctime)s [%(levelname)s] %(message)s")


def run_verification():
    print("=" * 80)
    print("DYNAMIVEST SYSTEM-WIDE ORCHESTRATION & REST API VERIFICATION")
    print("=" * 80)

    orchestrator = OrchestrationService()
    test_client = TestClient(app)

    # -------------------------------------------------------------------------
    # TEST 1: API HEALTH CHECK
    # -------------------------------------------------------------------------
    print("\n--- 1. API Health Check ---")
    resp = test_client.get("/api/v1/health")
    print(f"Status Code: {resp.status_code}")
    print(f"Payload: {json.dumps(resp.json(), indent=2)}")
    assert resp.status_code == 200, "Health check failed"

    # -------------------------------------------------------------------------
    # TEST 2: SINGLE-COMPANY MULTI-AGENT ANALYSIS WORKFLOW
    # -------------------------------------------------------------------------
    print("\n--- 2. Single-Company Multi-Agent Analysis (TCS) ---")
    res = orchestrator.analyze_company(symbol="TCS", force_refresh=False)
    print(f"Run ID: {res.run_id}")
    print(f"Status: [{res.status}]")
    print(f"Execution Duration: {res.duration_seconds:.2f}s")
    print("Execution Lineage:")
    for step in res.execution_lineage:
        cache_str = "[CACHED]" if step.get("cache_hit") else "[FRESH]"
        print(f"  - {step.get('agent_name'):<20} {step.get('status'):<12} {cache_str:<8} ({step.get('duration_seconds', 0.0):.2f}s) {step.get('details') or ''}")

    assert res.status in ["COMPLETED", "PARTIAL_SUCCESS"], f"Analysis failed: {res.errors}"

    # -------------------------------------------------------------------------
    # TEST 3: PORTFOLIO CONSTRUCTION WORKFLOW
    # -------------------------------------------------------------------------
    user_capital = 1_000_000.0  # INR 10 Lakhs
    candidates = sys.argv[1:] or ["TCS", "RELIANCE", "ITC"]
    print(f"\n--- 3. Portfolio Construction (Capital: INR {user_capital:,.2f}) ---")
    res_const = orchestrator.construct_portfolio(
        candidate_symbols=candidates,
        total_capital=user_capital,
        objective="MAX_SHARPE",
        constraints={
            "min_weight": 0.05,
            "max_weight": 0.50,
            "cash_buffer_weight": 0.05,
        },
    )
    print(f"Run ID: {res_const.run_id}")
    print(f"Status: [{res_const.status}]")
    print(f"Expected Annual Return: {res_const.data.get('expected_annual_return'):.2f}%")
    print(f"Expected Volatility:    {res_const.data.get('expected_annual_volatility'):.2f}%")
    print(f"Expected Sharpe Ratio:  {res_const.data.get('expected_sharpe_ratio'):.2f}")
    print(f"Cash Buffer:            INR {res_const.data.get('cash_value'):,.2f} ({res_const.data.get('cash_weight')*100:.1f}%)")
    print("Constituent Allocations:")
    for alloc in res_const.data.get("allocations", []):
        print(f"  - {alloc.get('symbol'):<10} {alloc.get('target_weight')*100:>5.1f}%  ->  INR {alloc.get('allocated_value'):>10,.2f} ({alloc.get('sector_name')})")

    assert res_const.status == "COMPLETED", f"Construction failed: {res_const.errors}"

    # -------------------------------------------------------------------------
    # TEST 4: PORTFOLIO HISTORICAL & TAIL RISK EVALUATION
    # -------------------------------------------------------------------------
    client_holdings = {"TCS": 0.50, "RELIANCE": 0.50}
    print(f"\n--- 4. Portfolio Evaluation (Holdings: {client_holdings}) ---")
    res_eval = orchestrator.evaluate_portfolio(
        holdings=client_holdings,
        total_capital=user_capital,
    )
    print(f"Run ID: {res_eval.run_id}")
    print(f"Status: [{res_eval.status}]")
    print(f"Historical CAGR:      {res_eval.data.get('cagr_annual_return'):.2f}%")
    print(f"Realized Volatility:  {res_eval.data.get('annualized_volatility'):.2f}%")
    print(f"Systematic Beta:      {res_eval.data.get('beta_nifty50'):.2f}")
    print(f"Realized Sharpe:      {res_eval.data.get('sharpe_ratio'):.2f}")
    print(f"Maximum Drawdown:     {res_eval.data.get('max_drawdown'):.2f}%")
    print(f"1D VaR (95%):         {res_eval.data.get('var_95_1d'):.2f}%")
    print("Risk Attribution (PCR):")
    for h in res_eval.data.get("holdings", []):
        print(f"  - {h.get('symbol'):<10} Weight: {h.get('weight')*100:>5.1f}% | Risk Contribution: {h.get('percentage_contribution_to_risk'):>5.1f}%")

    assert res_eval.status == "COMPLETED", f"Evaluation failed: {res_eval.errors}"

    # -------------------------------------------------------------------------
    # TEST 5: RISK-DRIVEN REBALANCING & TRADE RECONCILIATION
    # -------------------------------------------------------------------------
    current_portfolio = {"TCS": 0.60, "RELIANCE": 0.40}
    print(f"\n--- 5. Risk-Driven Rebalancing (Initial Value: INR {user_capital:,.2f}) ---")
    res_reb = orchestrator.rebalance_portfolio(
        holdings=current_portfolio,
        total_portfolio_value=user_capital,
        constraints={"min_weight": 0.05, "max_weight": 0.50, "cash_buffer_weight": 0.05},
    )
    print(f"Run ID: {res_reb.run_id}")
    print(f"Status: [{res_reb.status}]")
    print(f"Turnover:                 {res_reb.data.get('estimated_turnover_pct'):.2f}%")
    print(f"Total Friction Costs:     INR {res_reb.data.get('total_estimated_costs'):,.2f}")
    print(f"Pre-Rebalance Cash:       INR {res_reb.data.get('cash_value_current'):,.2f}")
    print(f"Post-Rebalance Cash:      INR {res_reb.data.get('cash_value_proposed'):,.2f}")
    print(f"Accounting Discrepancy:   INR {res_reb.data.get('accounting_discrepancy'):,.2f} [EXACT RECONCILED]")
    print("Reconciled Trade Orders:")
    for t in res_reb.data.get("trade_allocations", []):
        print(f"  - [{t.get('trade_direction'):<4}] {t.get('symbol'):<10} {t.get('current_weight')*100:>5.1f}% -> {t.get('target_weight')*100:>5.1f}% | Notional: INR {t.get('required_trade_notional'):>10,.2f}")

    assert res_reb.status == "COMPLETED", f"Rebalancing failed: {res_reb.errors}"
    assert res_reb.data.get("accounting_discrepancy") == 0.0, "Accounting discrepancy is not zero"

    # -------------------------------------------------------------------------
    # TEST 6: RUN AUDIT LOOKUP
    # -------------------------------------------------------------------------
    print(f"\n--- 6. Orchestration Run Audit Trail Lookup ---")
    audit = orchestrator.get_run(res_reb.run_id)
    assert audit is not None, "Failed to retrieve run from database"
    print(f"Retrieved Run ID: {audit.run_id}")
    print(f"Workflow Type:    {audit.workflow_type}")
    print(f"Status:           {audit.status}")
    print(f"Created At:       {audit.created_at}")

    print("\n" + "=" * 80)
    print("ALL ORCHESTRATION & REST API WORKFLOWS VERIFIED SUCCESSFULLY")
    print("=" * 80)


if __name__ == "__main__":
    run_verification()
