"""
Fundamental Analysis Agent Verification CLI

Executes the complete Fundamental Analysis Agent pipeline for any stock symbol:
- 5-Pillar Health Scorecard & Institutional Grade (A+, A, B, C, D)
- 3-Way & 5-Way DuPont Return on Equity (ROE) Decomposition
- Forensic Accounting & 9-Point Piotroski F-Score Audit
- Sloan Accrual Quality & Revenue/CFO Divergence Anomaly Detection
- Dynamic Industry Peer Benchmarking & Percentile Rankings
- Executive Research Synthesis
"""

import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agents.fundamental.agent import FundamentalAnalysisAgent


def verify_fundamental_agent(symbol: str = "TCS"):
    agent = FundamentalAnalysisAgent()
    try:
        print("=" * 88)
        print(f"RUNNING DYNAMIVEST FUNDAMENTAL ANALYSIS AGENT FOR: {symbol.upper()}")
        print("=" * 88)

        report = agent.analyze(symbol=symbol)
        if not report:
            print(f"❌ Could not retrieve fundamental data or resolve company for '{symbol}'.")
            return

        m = report.metadata
        sc = report.scorecard
        dp = report.dupont_analysis
        fo = report.forensics
        pb = report.peer_benchmark
        syn = report.synthesis

        print(f"Company             : {m.company_name} ({m.symbol})")
        print(f"Sector / Industry   : {m.sector_name} | {m.industry_name}")
        print(f"Framework Applied   : {'Financial Services / Banking' if m.is_financial_institution else 'Corporate & Industrial'}")
        print(f"Latest Fiscal Year  : FY {m.latest_fiscal_year}")
        print(f"Last Close Price    : ₹{m.last_close_price:,.2f}")
        print("-" * 88)

        # 1. Executive Scorecard & Grade
        print("\n1. 5-PILLAR FUNDAMENTAL HEALTH SCORECARD & GRADE")
        print("-" * 88)
        print(f"OVERALL HEALTH GRADE: [ {sc.health_grade} ] — {sc.overall_fundamental_score:.1f} / 100")
        print(f"Quality Summary     : {sc.grade_narrative}")
        print("\nPillar Breakdown (0-100):")
        print(f"  • Growth Quality Score            : {sc.growth_score:5.1f} / 100")
        print(f"  • Profitability & Moat Score      : {sc.profitability_score:5.1f} / 100")
        print(f"  • Solvency & Balance Sheet Score  : {sc.solvency_score:5.1f} / 100")
        print(f"  • Cash Flow & Quality Score       : {sc.cash_flow_quality_score:5.1f} / 100")
        print(f"  • Valuation Attractiveness Score  : {sc.valuation_attractiveness_score:5.1f} / 100")

        # 2. DuPont ROE Decomposition
        print("\n2. DUPONT RETURN ON EQUITY (ROE) DECOMPOSITION")
        print("-" * 88)
        if dp.calculated_roe is not None:
            print(f"Calculated ROE (3-Way): {dp.calculated_roe*100:+.2f}%")
            print(f"  = Net Profit Margin ({dp.net_profit_margin*100:.2f}%) × Asset Turnover ({dp.asset_turnover:.2f}x) × Financial Leverage ({dp.financial_leverage:.2f}x)")
            print("\n5-Way Component Drivers:")
            print(f"  • Operating Profit Margin (EBIT/Rev) : {dp.operating_margin*100:.2f}%")
            print(f"  • Interest Burden (PBT/EBIT)         : {dp.interest_burden:.2f}x  (Cost of debt drag)")
            print(f"  • Tax Burden (PAT/PBT)               : {dp.tax_burden:.2f}x  (Tax retention rate)")
            print(f"  • Asset Turnover (Rev/Assets)        : {dp.asset_turnover:.2f}x  (Asset velocity)")
            print(f"  • Financial Leverage (Assets/Equity) : {dp.financial_leverage:.2f}x  (Balance sheet gearing)")
            print(f"Primary ROE Engine    : {dp.primary_roe_driver}")
        else:
            print("DuPont analysis not applicable or inputs missing.")

        # 3. Forensic Accounting & Quality of Earnings
        print("\n3. FORENSIC ACCOUNTING & QUALITY OF EARNINGS AUDIT")
        print("-" * 88)
        pio = fo.piotroski
        print(f"Piotroski F-Score   : {pio.total_score} / 9  ({pio.health_classification})")
        print(f"  [+] Profitability : ROA > 0 ({pio.positive_roa}) | CFO > 0 ({pio.positive_cfo}) | ΔROA > 0 ({pio.roa_increasing}) | CFO > PAT ({pio.cfo_greater_than_pat})")
        print(f"  [+] Solvency/Liq  : Lower Lev ({pio.lower_leverage}) | Higher CR ({pio.higher_current_ratio}) | No Dilution ({pio.no_share_dilution})")
        print(f"  [+] Efficiency    : Higher GM ({pio.higher_gross_margin}) | Higher Asset Turnover ({pio.higher_asset_turnover})")

        sloan_str = f"{fo.sloan_accrual_ratio*100:+.2f}%" if fo.sloan_accrual_ratio is not None else "N/A"
        print(f"\nSloan Accrual Ratio : {sloan_str} — {fo.accrual_quality}")

        if fo.positive_quality_signals:
            print("\nPositive Fundamental Signals:")
            for sig in fo.positive_quality_signals:
                print(f"  ✓ {sig}")

        if fo.red_flags:
            print("\nForensic Red Flags & Warnings:")
            for rf in fo.red_flags:
                print(f"  ⚠ {rf}")
        else:
            print("\nForensic Red Flags: None detected. Financial reporting shows high cash backing.")

        # 4. Dynamic Industry Peer Benchmarking
        print(f"\n4. INDUSTRY PEER BENCHMARKING ({pb.peer_group_name} — {pb.peer_count} Peers in Universe)")
        print("-" * 88)
        print(f"{'Metric':<30} | {'Company':<10} | {'Peer Median':<12} | {'Peer Range':<16} | {'Percentile Rank'}")
        print("-" * 88)
        for pm in pb.metric_comparisons:
            val_str = f"{pm.company_value*100:+.1f}%" if ("Margin" in pm.metric_label or "Return" in pm.metric_label or "Growth" in pm.metric_label) and pm.company_value is not None else f"{pm.company_value:.2f}x" if pm.company_value is not None else "N/A"
            med_str = f"{pm.peer_median*100:+.1f}%" if ("Margin" in pm.metric_label or "Return" in pm.metric_label or "Growth" in pm.metric_label) and pm.peer_median is not None else f"{pm.peer_median:.2f}x" if pm.peer_median is not None else "N/A"
            min_str = f"{pm.peer_min*100:+.0f}%" if ("Margin" in pm.metric_label or "Return" in pm.metric_label or "Growth" in pm.metric_label) and pm.peer_min is not None else f"{pm.peer_min:.1f}" if pm.peer_min is not None else "N/A"
            max_str = f"{pm.peer_max*100:+.0f}%" if ("Margin" in pm.metric_label or "Return" in pm.metric_label or "Growth" in pm.metric_label) and pm.peer_max is not None else f"{pm.peer_max:.1f}" if pm.peer_max is not None else "N/A"
            range_str = f"{min_str} to {max_str}"
            rank_str = f"{pm.percentile_rank:4.1f}th %ile ({pm.relative_position})" if pm.percentile_rank is not None else "N/A"
            print(f"{pm.metric_label:<30} | {val_str:<10} | {med_str:<12} | {range_str:<16} | {rank_str}")

        print(f"\nCompetitive Positioning: {pb.competitive_advantage_summary}")

        # 5. Executive Synthesis & Risk Verdict
        print("\n5. EXECUTIVE RESEARCH SYNTHESIS & REASONING THESIS")
        print("-" * 88)
        print(f"Executive Verdict   : {syn.headline_verdict}")
        print(f"Fundamental Bias    : {syn.overall_fundamental_bias}")
        print(f"Earnings Stability  : {syn.earnings_sustainability_assessment}")

        print("\nCore Fundamental Strengths:")
        for st in syn.key_strengths:
            print(f"  [+] {st}")

        print("\nKey Weaknesses & Headwinds:")
        for wk in syn.key_weaknesses:
            print(f"  [-] {wk}")

        print("\nCritical Risks for Portfolio Manager:")
        for rk in syn.critical_risks:
            print(f"  ⚡ {rk}")

        print("\n" + "=" * 88)
        print("✓ Fundamental Analysis Agent execution completed successfully.")
        print("=" * 88)

    finally:
        agent.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "TCS"
    verify_fundamental_agent(symbol=symbol)


if __name__ == "__main__":
    main()
