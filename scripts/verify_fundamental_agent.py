#!/usr/bin/env python3
"""
Fundamental Analysis Agent Verification CLI

Executes the complete Fundamental Analysis Agent pipeline for any stock symbol:
- 5-Pillar Health Scorecard & Institutional Grade (A+, A, B, C, D)
- 3-Way & 5-Way DuPont Return on Equity (ROE) Decomposition
- Forensic Accounting & 9-Point Piotroski F-Score Audit
- Sloan Accrual Quality & Revenue/CFO Divergence Anomaly Detection
- Dynamic Industry Peer Benchmarking & Percentile Rankings
- Cash Conversion Bridge (PAT -> CFO -> FCF Reconciliation)
- Cost Structure & Operating Leverage Drivers
- Cross-Statement Consistency Triangulation
- Macro Sector & Broad Market Benchmarking (vs NIFTY 500)
- Data Quality & Metric Reconciliation Audit
- Structured Data Diagnostics & Verification Flags
- Executive Research Synthesis
"""

import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agents.fundamental.agent import FundamentalAnalysisAgent
from backend.agents.fundamental.formatting import (
    format_inr_currency,
    format_capex,
    format_percentage_diff,
)


def verify_fundamental_agent(symbol: str = "TCS"):
    agent = FundamentalAnalysisAgent()
    try:
        print("=" * 92)
        print(f"RUNNING DYNAMIVEST FUNDAMENTAL ANALYSIS AGENT FOR: {symbol.upper()}")
        print("=" * 92)

        report = agent.analyze(symbol=symbol)
        if not report:
            print(f"❌ Could not retrieve fundamental data or resolve company for '{symbol}'.")
            return

        m = report.metadata
        sc = report.scorecard
        dp = report.dupont_analysis
        fo = report.forensics
        pb = report.peer_benchmark
        cb = report.cash_conversion_bridge
        cs = report.cost_structure
        ct = report.cross_statement
        ms = report.market_sector_benchmark
        dq = report.data_quality
        syn = report.synthesis
        diags = report.diagnostic_requests

        print(f"Company             : {m.company_name} ({m.symbol})")
        print(f"Sector / Industry   : {m.sector_name} | {m.industry_name}")
        print(f"Framework Applied   : {'Financial Services / Banking' if m.is_financial_institution else 'Corporate & Industrial'}")
        print(f"Latest Fiscal Year  : FY {m.latest_fiscal_year}")
        print(f"Last Close Price    : ₹{m.last_close_price:,.2f}")
        print("-" * 92)

        # 1. Executive Scorecard & Grade
        print("\n1. 5-PILLAR FUNDAMENTAL HEALTH SCORECARD & GRADE")
        print("-" * 92)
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
        print("-" * 92)
        if dp.calculated_roe is not None:
            print(f"Calculated ROE (3-Way): {dp.calculated_roe*100:+.2f}%")
            print(f"  = Net Margin ({dp.net_profit_margin*100:.2f}%) × Asset Turnover ({dp.asset_turnover:.2f}x) × Leverage ({dp.financial_leverage:.2f}x)")
            print("\n5-Way Component Drivers:")
            print(f"  • Operating Profit Margin (EBIT/Rev) : {dp.operating_margin*100:.2f}%")
            print(f"  • Interest Burden (PBT/EBIT)         : {dp.interest_burden:.2f}x  (Cost of debt drag)")
            print(f"  • Tax Burden (PAT/PBT)               : {dp.tax_burden:.2f}x  (Tax retention rate)")
            print(f"  • Asset Turnover (Rev/Assets)        : {dp.asset_turnover:.2f}x  (Asset velocity)")
            print(f"  • Financial Leverage (Assets/Equity) : {dp.financial_leverage:.2f}x  (Balance sheet gearing)")
            print(f"Primary ROE Engine    : {dp.primary_roe_driver}")
        else:
            print("DuPont analysis not applicable or inputs missing.")

        # 3. Cash Conversion Bridge (PAT -> CFO -> FCF)
        print("\n3. CASH CONVERSION BRIDGE (PAT → CFO → FCF)")
        print("-" * 92)
        pat_str = format_inr_currency(cb.net_profit_pat)
        dep_str = format_inr_currency(cb.depreciation_amortization)
        wc_str = format_inr_currency(cb.working_capital_change)
        cfo_str = format_inr_currency(cb.operating_cash_flow_cfo)
        cpx_str = format_capex(cb.capital_expenditures_capex)
        fcf_str = format_inr_currency(cb.free_cash_flow_fcf)
        cfo_c = f"{cb.cfo_to_pat_ratio*100:.1f}%" if cb.cfo_to_pat_ratio else "N/A"
        fcf_c = f"{cb.fcf_to_pat_ratio*100:.1f}%" if cb.fcf_to_pat_ratio else "N/A"

        print(f"Reported Net Profit (PAT)       : {pat_str}")
        print(f"  (+) Depreciation & Non-Cash   : {dep_str}")
        print(f"  (±) Working Capital Changes   : {wc_str}")
        print(f"  (=) Operating Cash Flow (CFO) : {cfo_str}  [CFO / PAT Conversion: {cfo_c}]")
        print(f"  (-) Capital Expenditures      : {cpx_str}")
        print(f"  (=) Free Cash Flow (FCF)      : {fcf_str}  [FCF / PAT Conversion: {fcf_c}]")
        print(f"Conversion Quality Tier         : {cb.conversion_quality_tier}")
        print(f"Investigation Finding           : {cb.conversion_drivers_narrative}")

        # 4. P&L Cost Structure & Operating Leverage
        print("\n4. P&L COST STRUCTURE & OPERATING LEVERAGE DECOMPOSITION")
        print("-" * 92)
        cogs_s = f"{cs.cogs_to_revenue_pct*100:.1f}% of Rev" if cs.cogs_to_revenue_pct else "N/A"
        emp_s = f"{cs.employee_cost_to_revenue_pct*100:.1f}% of Rev" if cs.employee_cost_to_revenue_pct else "N/A"
        oth_s = f"{cs.other_expenses_to_revenue_pct*100:.1f}% of Rev" if cs.other_expenses_to_revenue_pct else "N/A"
        tax_s = f"{cs.effective_tax_rate_pct*100:.1f}% of PBT" if cs.effective_tax_rate_pct else "N/A"
        fin_s = f"{cs.finance_cost_to_ebit_pct*100:.1f}% of EBIT" if cs.finance_cost_to_ebit_pct else "N/A"
        lev_s = f"{cs.operating_leverage_factor:.2f}x" if cs.operating_leverage_factor else "N/A"

        print(f"Materials & COGS Ratio          : {cogs_s}")
        print(f"Employee Benefit Expenses       : {emp_s}")
        print(f"Other Operating Overheads (SG&A): {oth_s}")
        print(f"Effective Tax Rate              : {tax_s}")
        print(f"Finance Cost Drag on EBIT       : {fin_s}")
        print(f"Operating Leverage Factor       : {lev_s}  (% ΔEBIT / % ΔRevenue)")
        print(f"Cost & Margin Synthesis         : {cs.margin_sustainability_summary}")

        # 5. Cross-Statement Consistency Triangulation
        print("\n5. CROSS-STATEMENT CONSISTENCY TRIANGULATION")
        print("-" * 92)
        print(f"Cross-Statement Consistency Score: {ct.consistency_score:.1f} / 100")
        print(f"  • Revenue vs Receivables vs CFO: [ {ct.revenue_receivables_cfo_state} ]")
        print(f"  • Profit vs Cash & Debt Trend  : [ {ct.profit_cash_debt_state} ]")
        print(f"  • Asset Expansion vs Financing : [ {ct.capex_asset_debt_state} ]")
        print(f"  • Working Capital Trend        : [ {ct.working_capital_trend} ]")
        if ct.triangulation_flags:
            print("\nTriangulation Observations:")
            for flg in ct.triangulation_flags:
                print(f"  ✓ {flg}")

        # 6. Forensic Accounting & Quality of Earnings
        print("\n6. FORENSIC ACCOUNTING & QUALITY OF EARNINGS AUDIT")
        print("-" * 92)
        pio = fo.piotroski
        print(f"Piotroski F-Score   : {pio.total_score} / 9  ({pio.health_classification})")
        print(f"Evaluation Detail   : {pio.evaluation_summary}")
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

        # 7. Dynamic Industry Peer Benchmarking
        print(f"\n7. INDUSTRY PEER BENCHMARKING ({pb.peer_group_name} — {pb.peer_count} Peers in Universe)")
        print("-" * 92)
        print(f"{'Metric':<30} | {'Company':<10} | {'Peer Median':<12} | {'Peer Range':<16} | {'Percentile Rank'}")
        print("-" * 92)
        for pm in pb.metric_comparisons:
            val_str = f"{pm.company_value*100:+.1f}%" if ("Margin" in pm.metric_label or "Return" in pm.metric_label or "Growth" in pm.metric_label) and pm.company_value is not None else f"{pm.company_value:.2f}x" if pm.company_value is not None else "N/A"
            med_str = f"{pm.peer_median*100:+.1f}%" if ("Margin" in pm.metric_label or "Return" in pm.metric_label or "Growth" in pm.metric_label) and pm.peer_median is not None else f"{pm.peer_median:.2f}x" if pm.peer_median is not None else "N/A"
            min_str = f"{pm.peer_min*100:+.0f}%" if ("Margin" in pm.metric_label or "Return" in pm.metric_label or "Growth" in pm.metric_label) and pm.peer_min is not None else f"{pm.peer_min:.1f}" if pm.peer_min is not None else "N/A"
            max_str = f"{pm.peer_max*100:+.0f}%" if ("Margin" in pm.metric_label or "Return" in pm.metric_label or "Growth" in pm.metric_label) and pm.peer_max is not None else f"{pm.peer_max:.1f}" if pm.peer_max is not None else "N/A"
            range_str = f"{min_str} to {max_str}"
            rank_str = f"{pm.percentile_rank:4.1f}th %ile ({pm.relative_position})" if pm.percentile_rank is not None else "N/A"
            print(f"{pm.metric_label:<30} | {val_str:<10} | {med_str:<12} | {range_str:<16} | {rank_str}")

        print(f"\nCompetitive Positioning: {pb.competitive_advantage_summary}")

        # 8. Macro Sector & Broad Market Benchmarking
        print("\n8. MACRO SECTOR & BROAD MARKET BENCHMARKING")
        print("-" * 92)
        print(f"Sector Benchmark ({ms.sector_name} — {ms.sector_peers_count} Constituents):")
        s_roe_s = f"{ms.sector_median_roe*100:.1f}%" if ms.sector_median_roe else "N/A"
        s_pat_s = f"{ms.sector_median_pat_margin*100:.1f}%" if ms.sector_median_pat_margin else "N/A"
        s_pe_s = f"{ms.sector_median_pe:.1f}x" if ms.sector_median_pe else "N/A"
        print(f"  • Sector Medians : ROE = {s_roe_s} | PAT Margin = {s_pat_s} | P/E = {s_pe_s}")
        print(f"  • Sector Eval    : {ms.sector_relative_performance}")

        print(f"\nMarket Benchmark ({ms.market_benchmark_name}):")
        m_roe_s = f"{ms.market_median_roe*100:.1f}%" if ms.market_median_roe else "N/A"
        m_pe_s = f"{ms.market_median_pe:.1f}x" if ms.market_median_pe else "N/A"
        print(f"  • Market Medians : ROE = {m_roe_s} | P/E = {m_pe_s}")
        print(f"  • Market Eval    : {ms.market_relative_performance}")

        # 9. Data Quality & Metric Reconciliation Audit
        print("\n9. DATA QUALITY & RECONCILIATION AUDIT")
        print("-" * 92)
        print(f"Balance Sheet Identity Integrity : [ {dq.balance_sheet_integrity} ]")
        print(f"Unit Scale Validation            : [ {dq.unit_consistency_validation} ]")
        print(f"ROE Calculation Reconciliation   : [ {dq.roe_reconciliation_status} ]")
        print(f"  → {dq.roe_reconciliation_explanation}")
        print(f"Cash Flow Identity Integrity     : [ {dq.cash_flow_reconciliation_status} ]")
        print(f"Missing Critical Data Status     : [ {dq.missing_critical_data_status} ]")
        print(f"Calculation Anomalies Status     : [ {dq.calculation_anomalies_status} ]")

        # 10. Structured Diagnostics & Verification Requests
        if diags:
            print("\n10. DATA DIAGNOSTIC & VERIFICATION REGISTRY")
            print("-" * 92)
            for d in diags:
                print(f"  [{d.request_type.upper()}] Item: {d.item} (Severity: {d.severity})")
                print(f"    Reason: {d.reason}")
                if d.checks_required:
                    print(f"    Required Investigation: {', '.join(d.checks_required)}")

        # 11. Executive Synthesis & Risk Verdict
        print("\n11. EXECUTIVE RESEARCH SYNTHESIS & REASONING THESIS")
        print("-" * 92)
        print(f"Executive Verdict   : {syn.headline_verdict}")
        print(f"Fundamental Bias    : {syn.overall_fundamental_bias}")
        print(f"Earnings Stability  : {syn.earnings_sustainability_assessment}")

        print("\nCore Fundamental Strengths:")
        for st in syn.key_strengths:
            print(f"  [+] {st}")

        if syn.key_weaknesses:
            print("\nKey Weaknesses & Headwinds:")
            for wk in syn.key_weaknesses:
                print(f"  [-] {wk}")

        print("\nCritical Risks for Portfolio Manager:")
        for rk in syn.critical_risks:
            print(f"  ⚡ {rk}")

        print("\n" + "=" * 92)
        print("✓ Enhanced Fundamental Analysis Agent execution completed successfully.")
        print("=" * 92)

    finally:
        agent.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "TCS"
    verify_fundamental_agent(symbol=symbol)


if __name__ == "__main__":
    main()
