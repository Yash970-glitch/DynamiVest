#!/usr/bin/env python3
"""
Verification CLI for Financial News Intelligence & Catalyst Agent

Demonstrates:
1. API Quota tracking from `news_api_usage`.
2. Financial Impact Output (Direction, Magnitude 0-100, Confidence, Horizon, Reason).
3. Separation of Linguistic Sentiment vs Economic Financial Impact.
4. Multi-Entity Asymmetric Impacts (e.g. Crude shock hurting Auto/Paints, helping Oil Explorers).
5. Clean News Impact Summary (no regime or systemic risk contradictions).
6. Conditional Stock Move Filter (preserves API budget).
7. Historical Price Reaction (+1D, +3D, +5D, +20D or explicit UNAVAILABLE).
8. PostgreSQL Caching with Adaptive TTL.
"""

import sys
import json
from pathlib import Path
from datetime import datetime

# Automatically add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agents.news.service import NewsIntelligenceService


def main():
    print("\n" + "=" * 78)
    print("DYNAMIVEST — FINANCIAL NEWS & CATALYST INTELLIGENCE AGENT")
    print("=" * 78)

    service = NewsIntelligenceService()

    # 1. Quota Check
    print("\n[STEP 1] Checking Marketaux API Daily Quota Status...")
    quota_before = service.get_quota_status()
    print(f"  • Usage Date       : {quota_before['usage_date']}")
    print(f"  • Calls Used Today : {quota_before['calls_used']} / {quota_before['max_daily_calls']}")
    print(f"  • Remaining Budget : {quota_before['remaining_calls']} calls")
    print(f"  • Can Request API  : {quota_before['can_request']}")

    # 2. Macro & Market-Wide News Impact Analysis
    print("\n[STEP 2] Macro & Market-Wide Financial News Impact Analysis...")
    macro_state = service.get_market_news()

    print("\n  ================ NEWS IMPACT SUMMARY ================")
    print(f"  Positive Catalysts   : {macro_state.positive_catalysts_count}")
    print(f"  Negative Catalysts   : {macro_state.negative_catalysts_count}")
    print(f"  Neutral Catalysts    : {macro_state.neutral_catalysts_count}")
    print(f"  High-Impact Positive : {macro_state.high_impact_positive_count}")
    print(f"  High-Impact Negative : {macro_state.high_impact_negative_count}")
    print(f"  Net News Impact      : {macro_state.net_news_impact:+.1f} / 100 ({macro_state.dominant_direction}, confidence: {macro_state.confidence:.2f})")
    print("  =====================================================")

    if macro_state.dominant_negative_catalysts:
        print("\n  • Dominant Negative Catalysts:")
        for cat in macro_state.dominant_negative_catalysts:
            print(f"    - {cat}")

    if macro_state.dominant_positive_catalysts:
        print("\n  • Dominant Positive Catalysts:")
        for cat in macro_state.dominant_positive_catalysts:
            print(f"    - {cat}")

    # Sector Impact Breakdown
    if macro_state.sector_impact_map:
        print("\n  • Sector Impact Breakdown (Asymmetric Exposure):")
        for sector, imp in macro_state.sector_impact_map.items():
            dir_label = imp["direction"]
            mag = imp["magnitude"]
            sign = "+" if "POSITIVE" in dir_label else ("-" if "NEGATIVE" in dir_label else " ")
            print(f"    - {sector:26s} : {sign}{mag:2d} ({dir_label}) [{imp['time_horizon']}]")
            print(f"      Reason: {imp['reason']}")

    # Dominant Catalysts Details (Separating Sentiment from Financial Impact)
    if macro_state.active_macro_catalysts:
        print(f"\n  • Sample High-Impact Catalysts (Sentiment vs Financial Impact):")
        for idx, ev in enumerate(macro_state.active_macro_catalysts[:3], 1):
            p_imp = ev.primary_impact
            print(f"\n    {idx}. Event: \"{ev.headline}\"")
            print(f"       Category        : {ev.event_category} | Catalyst: {ev.catalyst_type.upper()}")
            print(f"       Article Tone    : {ev.article_sentiment_score:+.2f} (Linguistic Sentiment)")
            print(f"       Financial Impact: {p_imp.direction} (Magnitude: {p_imp.magnitude}/100, Confidence: {p_imp.confidence:.2f}, Horizon: {p_imp.time_horizon})")
            print(f"       Affected Entity : {p_imp.entity_name} ({p_imp.entity_type})")
            print(f"       Economic Reason : {p_imp.reason}")

    # 3. Conditional Stock-Specific Filter & Evaluation
    print("\n" + "-" * 78)
    print("[STEP 3] Company-Specific Impact Evaluation (Move-Driven Filter)...")

    # 3a. Normal Volatility Stock Test (ITC)
    test_calm_stock = "ITC"
    print(f"  • Evaluating {test_calm_stock} (check if move trigger is tripped)...")
    calm_state = service.get_company_news(test_calm_stock, force_fetch=False)
    if calm_state.fetch_suppressed:
        print(f"    🛡️ RESULT: Query SUPPRESSED! Reason: {calm_state.trigger_reason}")
        print(f"    Zero API calls consumed! Stock trading within normal volatility bands.")
    else:
        print(f"    ⚡ RESULT: Big Move Triggered! Fetched {calm_state.article_count} articles.")

    # 3b. Active / Target Stock Test (RELIANCE)
    test_active_stock = "RELIANCE"
    print(f"\n  • Evaluating {test_active_stock} (explicit evaluation)...")
    active_state = service.get_company_news(test_active_stock, force_fetch=True)
    print(f"    • Company           : {active_state.company_name} ({active_state.symbol})")
    print(f"    • Articles Analyzed : {active_state.article_count}")
    print(f"    • Article Sentiment : {active_state.average_article_sentiment:+.2f} (Linguistic tone)")
    print(f"    • Financial Impact  : {active_state.dominant_direction} (Net Score: {active_state.net_financial_impact_score:+.1f}/100, Confidence: {active_state.confidence:.2f})")
    print(f"    • Summary           : {active_state.catalyst_summary}")

    if active_state.catalyst_events:
        print(f"\n    • Key Company Catalysts & Historical Market Reaction:")
        for idx, ev in enumerate(active_state.catalyst_events[:2], 1):
            p_imp = ev.primary_impact
            rx = ev.historical_reaction
            print(f"      {idx}. Headline: {ev.headline}")
            print(f"         Impact  : {p_imp.direction} (Magnitude: {p_imp.magnitude}/100, Horizon: {p_imp.time_horizon})")
            print(f"         Reason  : {p_imp.reason}")
            if rx.status == "AVAILABLE":
                print(f"         Reaction: +1D: {rx.return_1d:+.2%}, +3D: {rx.return_3d:+.2% if rx.return_3d else 'N/A'}, +5D: {rx.return_5d:+.2% if rx.return_5d else 'N/A'}")
            else:
                print(f"         Reaction: market_reaction: UNAVAILABLE (future trading sessions have not elapsed)")

    # 4. PostgreSQL Cache Verification
    print("\n" + "-" * 78)
    print("[STEP 4] Verifying Adaptive PostgreSQL Cache-Hit (Zero API calls wasted)...")
    quota_mid = service.get_quota_status()
    calls_mid = quota_mid["calls_used"]

    # Re-fetch from cache
    _ = service.get_company_news(test_active_stock, force_refresh=False, force_fetch=True)
    _ = service.get_market_news(force_refresh=False)

    quota_post = service.get_quota_status()
    calls_post = quota_post["calls_used"]

    if calls_mid == calls_post:
        print(f"  ✅ SUCCESS: Cache Hit confirmed! API calls remained unchanged at {calls_post} (0 API quota used).")
    else:
        print(f"  ⚠️ Calls incremented from {calls_mid} to {calls_post}.")

    # 5. Full Synthesis Report Payload for Reasoning Agent
    print("\n" + "-" * 78)
    print("[STEP 5] Generating Structured News Intelligence Payload for Reasoning Agent...")
    report = service.get_news_intelligence_report(symbols=["RELIANCE", "TCS"])
    print(f"  • As of Date        : {report.as_of_date}")
    print(f"  • Total Catalysts   : {len(report.all_recent_events)}")
    print(f"  • Executive Report  :\n    \"{report.executive_summary}\"")

    quota_final = service.get_quota_status()
    print(f"\n[FINAL QUOTA STATUS] {quota_final['calls_used']}/{quota_final['max_daily_calls']} calls used today. Remaining: {quota_final['remaining_calls']}")
    print("=" * 78 + "\n")


if __name__ == "__main__":
    main()
