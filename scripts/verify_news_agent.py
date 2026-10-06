#!/usr/bin/env python3
"""
Verification CLI for News Intelligence & Catalyst Agent

Demonstrates:
1. API Quota tracking from `news_api_usage`.
2. Macro & Big Market-Wide Event Focus (Crude Oil, RBI Monetary Policy, FX, Systemic Shocks).
3. Institutional Economic Transmission Mechanics & Sector Vulnerability Matrix.
4. Conditional Stock Move Filter (suppresses routine stocks, triggers only on large moves |ΔP| >= 2.5%).
5. PostgreSQL Caching with Adaptive TTL (zero API quota wasted on cached queries).
6. Rich Qualitative Intelligence Synthesis for downstream Reasoning Agent.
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
    print("DYNAMIVEST — MACRO NEWS & MARKET CATALYST INTELLIGENCE AGENT")
    print("=" * 78)

    service = NewsIntelligenceService()

    # 1. Quota Check
    print("\n[STEP 1] Checking Marketaux API Daily Quota Status...")
    quota_before = service.get_quota_status()
    print(f"  • Usage Date       : {quota_before['usage_date']}")
    print(f"  • Calls Used Today : {quota_before['calls_used']} / {quota_before['max_daily_calls']}")
    print(f"  • Remaining Budget : {quota_before['remaining_calls']} calls")
    print(f"  • Can Request API  : {quota_before['can_request']}")

    # 2. Big Macro & Market-Wide Events (Top Priority)
    print("\n[STEP 2] Fetching Big Macro & Market-Moving Catalyst Streams...")
    market_state = service.get_market_news()
    print(f"  • Overall Market Tone: {market_state.sentiment_label} ({market_state.overall_market_sentiment:+.4f})")
    print(f"  • Systemic Risk Level: {market_state.systemic_risk_level}")
    print(f"  • Macro Theme Focus  : {market_state.macro_theme}")
    print(f"\n  • Economic Transmission Analysis:")
    print(f"    \"{market_state.transmission_analysis}\"")

    if market_state.sector_vulnerability_matrix:
        print("\n  • Sector Vulnerability / Opportunity Matrix:")
        for sector, impact in market_state.sector_vulnerability_matrix.items():
            print(f"    - {sector:25s}: {impact}")

    if market_state.active_macro_catalysts:
        print(f"\n  • Dominant Macro Catalysts Tracked ({len(market_state.active_macro_catalysts)} events):")
        for idx, ev in enumerate(market_state.active_macro_catalysts[:4], 1):
            print(f"\n    {idx}. [{ev.severity_level.upper()} | {ev.catalyst_type.upper()}] (Importance: {ev.importance_score}/100)")
            print(f"       Headline: {ev.headline}")
            print(f"       Transmission: {ev.transmission_mechanism}")
            print(f"       Impacted Sectors: {', '.join(ev.impacted_sectors) if ev.impacted_sectors else 'Broad Market'}")
            print(f"       Second-Order Implication: {ev.second_order_implications}")

    # 3. Conditional Stock News Ingestion (Move-Driven Filter)
    print("\n" + "-" * 78)
    print("[STEP 3] Testing Conditional Stock-Specific Filter (Quota Preservation)...")

    # 3a. Normal Volatility Stock Test (e.g. INFY or ITC)
    test_calm_stock = "ITC"
    print(f"  • Evaluating {test_calm_stock} for event-driven trigger...")
    calm_state = service.get_company_news(test_calm_stock, force_fetch=False)
    if calm_state.fetch_suppressed:
        print(f"    🛡️ RESULT: Query SUPPRESSED! Reason: {calm_state.trigger_reason}")
        print(f"    Zero API calls consumed! {test_calm_stock} is trading within normal volatility bands.")
    else:
        print(f"    ⚡ RESULT: Big Move Triggered! Fetched {calm_state.article_count} news articles.")

    # 3b. High-Move Stock Test (using force_fetch or anomalous mover)
    test_active_stock = "RELIANCE"
    print(f"\n  • Evaluating {test_active_stock} (high priority corporate / IPO catalyst)...")
    active_state = service.get_company_news(test_active_stock, force_fetch=True)
    print(f"    ⚡ Fetched {active_state.article_count} articles for {active_state.company_name}")
    print(f"    • Sentiment: {active_state.sentiment_label} ({active_state.average_sentiment:+.2f})")
    print(f"    • Catalyst Summary: {active_state.catalyst_summary[:120]}...")

    # 4. PostgreSQL Cache Verification
    print("\n" + "-" * 78)
    print("[STEP 4] Verifying Adaptive PostgreSQL Cache-Hit (Zero API calls wasted)...")
    quota_mid = service.get_quota_status()
    calls_mid = quota_mid["calls_used"]

    # Re-fetch RELIANCE and Market News from cache
    _ = service.get_company_news(test_active_stock, force_refresh=False, force_fetch=True)
    _ = service.get_market_news(force_refresh=False)

    quota_post = service.get_quota_status()
    calls_post = quota_post["calls_used"]

    if calls_mid == calls_post:
        print(f"  ✅ SUCCESS: Cache Hit confirmed! API calls remained unchanged at {calls_post}.")
    else:
        print(f"  ⚠️ Note: Calls incremented from {calls_mid} to {calls_post}.")

    # 5. Full Synthesis Report for Reasoning Agent
    print("\n" + "-" * 78)
    print("[STEP 5] Generating Full News Intelligence Synthesis Report...")
    report = service.get_news_intelligence_report()
    print(f"  • As of Date        : {report.as_of_date}")
    print(f"  • Total Catalysts   : {len(report.all_recent_events)}")
    print(f"\n  • Executive Synthesis Narrative for Reasoning Agent:")
    print(f"    \"{report.executive_summary}\"")

    quota_final = service.get_quota_status()
    print(f"\n[FINAL QUOTA STATUS] {quota_final['calls_used']}/{quota_final['max_daily_calls']} calls used today. Budget Remaining: {quota_final['remaining_calls']}")
    print("=" * 78 + "\n")


if __name__ == "__main__":
    main()
