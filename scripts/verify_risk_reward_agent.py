#!/usr/bin/env python3
"""
Risk & Reward Agent Verification CLI

Runs the full Risk & Reward assessment pipeline for any stock symbol:
- Evidence Store multi-agent lookup / auto-orchestration
- Empirical RBI 10Y G-Sec Yield rate reference
- Systematic risk & downside metrics (Beta, Downside Beta, VaR 95/99%, CVaR 95/99%, Max Drawdown)
- CAPM hurdle rate & auditable ERP provenance metadata
- Explainable expected return decomposition (Baseline Rf + Fundamental + Technical + Market + News)
- Ex-ante & Trailing Realized Jensen's Alpha
- Standardized risk-adjusted efficiency (Sharpe, Sortino, Treynor, Calmar, IR, Omega)
- Scenario distribution (Bull, Base, Bear)
- Sector peer opportunity scanner (Same Risk Higher Return / Lower Risk Same Return)
"""

import os
import sys
from pathlib import Path

# Add project root and auto-re-exec with virtual environment python if needed
PROJECT_ROOT = Path(__file__).resolve().parent.parent
venv_python = PROJECT_ROOT / ".venv" / "bin" / "python"
if venv_python.exists() and sys.executable != str(venv_python):
    os.execv(str(venv_python), [str(venv_python)] + sys.argv)

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agents.risk_reward.service import RiskRewardService


def verify_risk_reward_agent(symbol: str = "TCS"):
    clean_sym = symbol.strip().upper()
    print("\n" + "=" * 85)
    print(f"DYNAMIVEST — RISK & REWARD AGENT ASSESSMENT: {clean_sym}")
    print("=" * 85)

    service = RiskRewardService()
    try:
        rep = service.assess_security(clean_sym)
        if not rep:
            print(f"\n❌ Could not resolve company or insufficient price history for '{clean_sym}'.")
            return

        print(f"\nSECURITY       : {rep['symbol']} ({rep['company_name']})")
        print(f"SECTOR         : {rep['sector_name']}")
        print(f"DATA AS OF     : {rep['data_as_of']}")
        print(f"ATTRACTIVENESS : {rep['standalone_attractiveness']} (Confidence: {rep['confidence_score']*100:.1f}%)")
        print("=" * 85)

        # 1. Systematic & Downside Risk Profile
        hr = rep['historical_risk']
        rp = rep['risk_profile']
        print("\n[1] SYSTEMATIC & DOWNSIDE RISK PROFILE")
        print(f"  • Composite Risk Tier     : {rp['risk_tier']} (Score: {rp['overall_risk_score']:.1f}/100)")
        print(f"  • Annualized Volatility   : 20D: {hr['volatility_20d']}% | 60D: {hr['volatility_60d']}% | 252D: {hr['volatility_252d']}%")
        print(f"  • Systematic Beta NIFTY 50: {hr['beta_nifty50']:.2f} (Correlation: {hr['correlation_nifty50']:.2f})")
        if hr.get('beta_sector') is not None:
            print(f"  • Sector Benchmark Beta   : {hr['beta_sector']:.2f}")
        print(f"  • Downside Beta           : {hr['downside_beta']:.2f} (Beta Stability Ratio: {hr['beta_stability_ratio']:.2f})")
        print(f"  • Downside Deviation      : {hr['downside_deviation']}%")
        print(f"  • Historical 1D VaR       : 95%: {hr['var_95_1d']}% | 99%: {hr['var_99_1d']}%")
        print(f"  • Historical 1D CVaR      : 95%: {hr['cvar_95_1d']}% | 99%: {hr['cvar_99_1d']}%")
        print(f"  • Maximum Drawdown        : {hr['max_drawdown']}% (Current DD: {hr['current_drawdown']}%)")
        print(f"  • Liquidity Tier          : {hr['liquidity_proxy_tier']} (Avg Daily Vol: {hr['average_daily_volume']:,.0f} shares)")

        # 2. CAPM Hurdle & ERP Audit
        rq = rep['required_return']
        rf = rep['risk_free_rate_ref']
        erp_meta = rq.get('erp_metadata', {})
        print("\n[2] REQUIRED RETURN / HURDLE RATE (CAPM)")
        print(f"  • Benchmark 10Y G-Sec Rf  : {rf['rate_percent']:.2f}% (Source: {rf['source']}, As-of: {rf['as_of_date']})")
        print(f"  • Equity Risk Premium     : {rq['market_equity_risk_premium']:.2f}%")
        print(f"  • CAPM Hurdle Rate        : {rq['capm_hurdle_rate']:.2f}% (Rf + Beta × ERP)")
        print(f"  • Adjusted Hurdle Rate    : {rq['adjusted_hurdle_rate']:.2f}%")
        if rq.get('risk_premia_breakdown'):
            for p in rq['risk_premia_breakdown']:
                print(f"    + {p['premium_name']}: +{p['magnitude_pct']:.2f}% ({p['evidence']})")
        print(f"  • ERP Audit Source        : {erp_meta.get('source', 'NSE Long-Term Excess Spread')}")

        # 3. Explainable Expected Return Decomposition
        er = rep['expected_return']
        lt = er['long_term_12m']
        cb = lt.get('contributions', {})
        print("\n[3] EXPLAINABLE EXPECTED RETURN DECOMPOSITION (12M)")
        if cb:
            print(f"  • Baseline Rf Drift       : +{cb.get('baseline_rf_rate', 0.0):.2f}% (10Y G-Sec par yield)")
            print(f"  • Fundamental Anchor      : +{cb.get('fundamental_anchor_contribution', 0.0):.2f}% (ROE & Margin Durability)")
            print(f"  • Technical Momentum      : {cb.get('technical_momentum_contribution', 0.0):+.2f}% (Trend & baseline forecast)")
            print(f"  • Market Regime Spread    : +{cb.get('market_regime_contribution', 0.0):.2f}% (Macro Sector Sentiment)")
            print(f"  • News Catalyst Impact    : {cb.get('news_catalyst_contribution', 0.0):+.2f}%")
            print(f"  • Tail Risk Penalty       : {cb.get('risk_penalty_discount', 0.0):+.2f}%")
            print(f"  ---------------------------------------------------------")
            print(f"  = Total Expected 12M Return: {cb.get('total_expected_return', 0.0):.2f}%")
        else:
            print(f"  • Expected Return 12M     : {lt['expected_return_pct']:.2f}% (Anchor: {lt['primary_anchor']})")

        print(f"\n  Multi-Horizon Forecasts:")
        st = er['short_term_20d']
        mt = er['medium_term_60d']
        print(f"  • Short-Term  (20D)       : {st['expected_return_pct']:+.2f}% [Range: {st['uncertainty_range_lower']}% to {st['uncertainty_range_upper']}%] (Anchor: {st['primary_anchor']})")
        print(f"  • Medium-Term (60D)       : {mt['expected_return_pct']:+.2f}% [Range: {mt['uncertainty_range_lower']}% to {mt['uncertainty_range_upper']}%] (Anchor: {mt['primary_anchor']})")
        print(f"  • Long-Term   (12M)       : {lt['expected_return_pct']:+.2f}% [Range: {lt['uncertainty_range_lower']}% to {lt['uncertainty_range_upper']}%] (Confidence: {lt['confidence']*100:.0f}%)")

        # 4. Alpha Evaluation
        al = rep['alpha_assessment']
        print("\n[4] ALPHA EVALUATION")
        print(f"  • Ex-Ante 12M Alpha       : {al['expected_alpha_capm_12m']:+.2f}% (vs CAPM Hurdle)")
        print(f"  • Ex-Ante 20D Alpha       : {al['expected_alpha_short_term']:+.2f}% (vs Prorated Hurdle)")
        print(f"  • Excess Market Return    : {al['expected_excess_market_return']:+.2f}% (vs Benchmark)")
        if al.get('realized_alpha_1y') is not None:
            print(f"  • Trailing 1Y Realized Alpha: {al['realized_alpha_1y']:+.2f}% (Jensen's Alpha)")

        # 5. Risk-Adjusted Efficiency Metrics
        ra = rep['risk_adjusted_metrics']
        print("\n[5] RISK-ADJUSTED EFFICIENCY RATIOS")
        print(f"  • Sharpe Ratio            : {ra['sharpe_ratio']:.2f}")
        print(f"  • Sortino Ratio           : {ra['sortino_ratio']:.2f}")
        print(f"  • Treynor Ratio           : {ra['treynor_ratio']:.2f}")
        print(f"  • Calmar Ratio            : {ra['calmar_ratio']:.2f}")
        if ra.get('information_ratio') is not None:
            print(f"  • Information Ratio       : {ra['information_ratio']:.2f}")
        if ra.get('omega_ratio') is not None:
            print(f"  • Omega Ratio             : {ra['omega_ratio']:.2f}")
        print(f"  • Risk-Reward Score       : {ra['risk_reward_ratio']:.2f} (> 1.0 is favorable)")

        # 6. Scenario Distribution
        sc = rep['scenarios']
        print("\n[6] SCENARIO DISTRIBUTION (Probability-Calibrated)")
        bull = sc['bull_scenario']
        base = sc['base_scenario']
        bear = sc['bear_scenario']
        print(f"  • Bull Scenario (p={bull['probability']:.2f})  : {bull['expected_return_pct']:+.2f}% — {bull['scenario_narrative']}")
        print(f"  • Base Scenario (p={base['probability']:.2f})  : {base['expected_return_pct']:+.2f}% — {base['scenario_narrative']}")
        print(f"  • Bear Scenario (p={bear['probability']:.2f})  : {bear['expected_return_pct']:+.2f}% — {bear['scenario_narrative']}")

        # 7. Sector Peer Opportunity Alternatives
        opps = rep.get('superior_alternatives', [])
        print(f"\n[7] SECTOR PEER OPPORTUNITY COMPARISON ({len(opps)} identified)")
        if opps:
            for idx, o in enumerate(opps, 1):
                print(f"  {idx}. [{o['comparison_type']}] {o['symbol']} ({o['company_name']})")
                print(f"     Expected Return 12M: {o['peer_expected_return_12m']:.2f}% | Volatility: {o['peer_volatility']:.2f}% | Sortino: {o['peer_sortino']:.2f}")
                print(f"     Advantage: {o['comparative_advantage_narrative']}")
        else:
            print("  • No superior peer alternatives identified in sector with higher return at equal/lower risk.")

        # 8. Guardrails Confirmation
        print("\n" + "=" * 85)
        print("GUARDRAILS: Quantitative Assessment Only. Strictly NO BUY/SELL/HOLD advice.")
        print("Snapshot persisted to agent_analyses and latest_agent_analyses view.")
        print("=" * 85 + "\n")

    finally:
        service.close()


if __name__ == "__main__":
    target_symbol = sys.argv[1] if len(sys.argv) > 1 else "TCS"
    verify_risk_reward_agent(target_symbol)
