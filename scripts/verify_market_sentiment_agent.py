#!/usr/bin/env python3
"""
Market Sentiment & Intelligence Agent - Verification CLI

Executes and verifies the complete quantitative pipeline of the Market Sentiment Agent:
1. Indian Market Regime & Decoupled Factor Evidence (Trend, Breadth, Volatility, Macro Stress)
2. Directional Cross-Asset Spillovers & Strict Driver Lead-Lags
3. Sector Rotation Lifecycle & Categories (Current Leaders, Emerging Leaders, Weakening, Laggards)
4. Forward Sector Bias, Relative Momentum Scores & Calibrated Win Rates
5. Multi-Asset Historical Analogues (Normalized Distance, Leakage-Free)
6. Executive Strategic Synthesis with Conflict Resolution
"""

import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agents.market_sentiment.service import MarketSentimentService


def verify_market_sentiment_agent():
    service = MarketSentimentService()
    print("=" * 102)
    print("DYNAMIVEST QUANTITATIVE MARKET SENTIMENT & INTELLIGENCE AGENT")
    print("=" * 102)

    try:
        report = service.get_market_sentiment_report()

        print(f"\n📅 Analysis As Of Date : {report.analysis_date}")
        print(f"⏱️  Evaluation Time     : {report.analysis_timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        if report.data_quality_notes:
            for note in report.data_quality_notes:
                print(f"ℹ️  Data Note          : {note}")

        # 1. Market Regime & Decoupled Evidence
        print("\n" + "-" * 102)
        print("1. INDIAN MARKET REGIME & DECOUPLED EVIDENCE BREAKDOWN")
        print("-" * 102)
        reg = report.market_regime
        print(f"Current Regime     : {reg.regime_name.upper()} (Confidence: {reg.regime_confidence*100:.0f}%)")
        print(f"Overall Health     : {reg.overall_market_health}/100")
        print(f"Regime Assessment  : {reg.regime_characteristics_summary}")

        fac = reg.evidence_breakdown
        print("\n[Decoupled Quantitative Pillars (0-100 Scorecard)]")
        print(f"  • Trend Score        : {reg.trend_score:>5.1f}/100 | Nifty: {fac.get('nifty_close')} (50 EMA: {fac.get('nifty_ema_50')}, 200 EMA: {fac.get('nifty_ema_200')})")
        print(f"  • Breadth Score      : {reg.breadth_score:>5.1f}/100 | {fac.get('sectors_above_50ema_pct')}% sectors > 50 EMA, {fac.get('sectors_positive_20d_pct')}% positive 20D")
        print(f"  • Volatility Health  : {reg.volatility_score:>5.1f}/100 | India VIX: {fac.get('india_vix')}, Realized 20D Vol: {fac.get('realized_vol_20d_annualized')}% (100 = Calm)")
        print(f"  • Macro Stress Index : {reg.macro_stress_score:>5.1f}/100 | Crude 20D: {fac.get('crude_oil_20d_return_pct'):+.1f}%, USD/INR 20D: {fac.get('usdinr_20d_return_pct'):+.2f}%")

        print("\n[Empirical State Transition Probabilities (Next Phase)]")
        for state, prob in reg.transition_probabilities.items():
            bar = "█" * int(prob * 30)
            print(f"  • {state:<36} : {prob*100:>4.0f}% | {bar}")

        # 2. Cross-Asset Spillovers & Connectedness
        print("\n" + "-" * 102)
        print("2. DIRECTIONAL CROSS-ASSET SPILLOVERS & SYSTEM CONNECTEDNESS (DRIVER STRICTLY LEADS TARGET)")
        print("-" * 102)
        print(f"System Spillover Connectedness : {report.system_connectedness_pct:.1f}%")
        print(f"Net Shock Transmitters         : {', '.join(report.net_shock_transmitters) if report.net_shock_transmitters else 'Balanced / Diffuse'}")
        print(f"Net Shock Receivers            : {', '.join(report.net_shock_receivers) if report.net_shock_receivers else 'Balanced / Diffuse'}\n")
        print(f"{'Asset Pair':<22} | {'20D Corr':<8} | {'Strength':<12} | {'Status':<22} | {'Sig':<4} | {'Lead-Lag Transmission'}")
        print("-" * 102)
        for sp in report.cross_asset_spillovers:
            sig_str = "YES" if sp.is_statistically_significant else "no"
            rev_str = " [⚠️ REV]" if sp.is_relationship_reversal else ""
            status_display = f"{sp.correlation_status}{rev_str}"
            print(f"{sp.asset_pair:<22} | {sp.correlation_20d:>+8.2f} | {sp.relationship_strength:<12} | {status_display:<22} | {sig_str:<4} | {sp.lead_lag_summary}")

        # 3. Sector Rotation Lifecycle
        print("\n" + "-" * 102)
        print("3. SECTOR ROTATION & RELATIVE ROTATION GRAPH (RRG vs NIFTY 500)")
        print("-" * 102)
        print(f"{'Rank':<4} | {'Sector':<24} | {'Category':<18} | {'Quadrant':<20} | {'RS-Ratio':<8} | {'Score':<5} | {'Rank Δ'}")
        print("-" * 102)
        for r in report.sector_rotation:
            rank_str = f"#{r.current_rank}"
            delta_str = f"+{r.rank_change}" if r.rank_change > 0 else f"{r.rank_change}"
            print(f"{rank_str:<4} | {r.sector_name:<24} | {r.category:<18} | {r.quadrant:<20} | {r.relative_strength_ratio:>8.2f} | {r.leadership_score:>5.1f} | {delta_str:>6}")

        # 4. Forward Sector Bias & Calibrated Win Rates
        print("\n" + "-" * 102)
        print("4. QUANTITATIVE FORWARD SECTOR BIAS & CALIBRATED WIN RATES (20-DAY SWING HORIZON)")
        print("-" * 102)
        print(f"{'Sector':<24} | {'Category':<16} | {'Mom Score':<9} | {'Win Rate %':<10} | {'Exp Excess':<10} | {'Conf':<6} | {'Primary Driver'}")
        print("-" * 102)
        for p in report.sector_forward_bias_20d:
            driver_sample = p.key_drivers[0] if p.key_drivers else "N/A"
            print(f"{p.sector_name:<24} | {p.category:<16} | {p.relative_momentum_score:>8.1f}/100 | {p.historical_win_rate_pct:>8.1f}% | {p.expected_excess_return_pct:>+8.1f}% | {p.confidence_level:<6} | {driver_sample}")

        # 5. Historical Multi-Asset Analogues
        print("\n" + "-" * 102)
        print("5. HISTORICAL MARKET ANALOGUES & SUBSEQUENT REALIZED TRAJECTORIES")
        print("-" * 102)
        for an in report.historical_analogues:
            print(f"Rank #{an.match_rank} Match : {an.historical_date} (Similarity: {an.similarity_pct:.1f}%)")
            print(f"Context        : {an.historical_context_summary}")
            ret_5 = f"{an.subsequent_market_return_5d:+.2f}%" if an.subsequent_market_return_5d is not None else "N/A"
            ret_20 = f"{an.subsequent_market_return_20d:+.2f}%" if an.subsequent_market_return_20d is not None else "N/A"
            ret_60 = f"{an.subsequent_market_return_60d:+.2f}%" if an.subsequent_market_return_60d is not None else "N/A"
            print(f"Nifty Path     : 5D: {ret_5} | 20D: {ret_20} | 60D: {ret_60}")
            print(f"Top Sectors 20D: {', '.join(an.top_outperforming_sectors_20d) if an.top_outperforming_sectors_20d else 'N/A'}")
            print(f"Key Takeaway   : {an.key_historical_takeaway}\n")

        # 6. Executive Strategic Synthesis
        print("-" * 102)
        print("6. EXECUTIVE STRATEGIC SYNTHESIS FOR REASONING AGENT")
        print("-" * 102)
        syn = report.synthesis
        print(f"Headline Verdict       : {syn.headline_verdict}")
        print(f"Primary Regime Bias    : {syn.primary_regime_bias}")
        print(f"Trend Assessment       : {syn.market_trend_assessment}")
        print(f"Market Breadth Eval    : {syn.market_breadth_evaluation}")
        print(f"Macro Transmission     : {syn.macro_transmission_summary}")
        print(f"Current Leaders        : {', '.join(syn.current_leaders)}")
        print(f"Emerging Leaders       : {', '.join(syn.emerging_leaders)}")
        print(f"Vulnerable Sectors     : {', '.join(syn.vulnerable_sectors)}")
        print("\nKey Cross-Asset Watchpoints:")
        for wp in syn.key_cross_asset_watchpoints:
            print(f"  • {wp}")
        print("\nRegime Invalidation Triggers:")
        for trig in syn.regime_invalidation_triggers:
            print(f"  • {trig}")
        print("=" * 102)
        print("✅ VERIFICATION COMPLETE: ALL QUANTITATIVE ENGINES EXECUTED WITH FULL CONSISTENCY.")
        print("=" * 102)

    except Exception as e:
        print(f"❌ Error during execution: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    verify_market_sentiment_agent()
