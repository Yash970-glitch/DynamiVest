"""
Technical Analysis Agent Verification CLI

Runs the full Technical Analysis Agent pipeline for any stock symbol:
- Deterministic Confluence
- Market Structure & Support / Resistance
- Pattern & Relationship Similarity Model
- Baseline Probabilistic Price Path Forecast
- Technical Synthesis & Risk Assessment
"""

import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agents.technical.agent import TechnicalAnalysisAgent


def verify_technical_agent(symbol: str = "TCS", horizon: int = 21):
    agent = TechnicalAnalysisAgent()
    try:
        print("=" * 85)
        print(f"RUNNING DYNAMIVEST TECHNICAL ANALYSIS AGENT FOR: {symbol.upper()}")
        print("=" * 85)

        report = agent.analyze(symbol=symbol, forecast_horizon_days=horizon)
        if not report:
            print(f"❌ Could not retrieve technical data or resolve company for '{symbol}'.")
            return

        sec = report.security_info
        st = report.technical_state
        ind = report.indicator_evidence
        ms = report.market_structure
        pat = report.pattern_relationship
        kr = report.price_forecast
        syn = report.synthesis

        print(f"Company             : {sec.company_name} ({sec.symbol})")
        print(f"Company ID          : {sec.company_id}")
        print(f"Timeframe           : {sec.timeframe}")
        print(f"Historical Coverage : {sec.data_start_date} to {sec.data_end_date}")
        print(f"Last Close Price    : ₹{sec.last_close_price:,.2f}")
        print("-" * 85)

        # 1. Technical State
        print("\n1. TECHNICAL MARKET STATE")
        print("-" * 85)
        print(f"Trend State         : {st.trend_state}")
        print(f"Market Structure    : {st.market_structure}")
        print(f"Momentum Regime     : {st.momentum_regime}")
        print(f"Volatility Regime   : {st.volatility_regime}")
        print(f"Volume State        : {st.volume_state}")
        print(f"Drawdown State      : {st.drawdown_state}")

        # 2. Indicator Evidence
        print("\n2. DETERMINISTIC INDICATOR EVIDENCE")
        print("-" * 85)
        print(f"EMA Stack Order     : {ind.ema_stack_order}")
        p_ema20 = f"{ind.price_vs_ema20*100:+.2f}%" if ind.price_vs_ema20 is not None else "N/A"
        p_ema50 = f"{ind.price_vs_ema50*100:+.2f}%" if ind.price_vs_ema50 is not None else "N/A"
        p_ema200 = f"{ind.price_vs_ema200*100:+.2f}%" if ind.price_vs_ema200 is not None else "N/A"
        print(f"Price vs EMAs       : vs EMA20: {p_ema20} | vs EMA50: {p_ema50} | vs EMA200: {p_ema200}")

        r5 = f"{ind.return_5d*100:+.2f}%" if ind.return_5d is not None else "N/A"
        r20 = f"{ind.return_20d*100:+.2f}%" if ind.return_20d is not None else "N/A"
        r60 = f"{ind.return_60d*100:+.2f}%" if ind.return_60d is not None else "N/A"
        print(f"Returns             : 5-Day: {r5} | 20-Day: {r20} | 60-Day: {r60}")

        rsi_val = f"{ind.rsi_14:.2f}" if ind.rsi_14 is not None else "N/A"
        print(f"RSI-14 Momentum     : {rsi_val} ({ind.rsi_state})")
        macd_val = f"{ind.macd_histogram:+.2f}" if ind.macd_histogram is not None else "N/A"
        print(f"MACD Histogram      : {macd_val} ({ind.macd_regime})")

        atr_val = f"{ind.atr_pct*100:.2f}%" if ind.atr_pct is not None else "N/A"
        vol_val = f"{ind.volatility_20d*100:.2f}% (Ann.)" if ind.volatility_20d is not None else "N/A"
        print(f"Volatility / ATR    : ATR-14: {atr_val} | Realized 20D Vol: {vol_val}")

        # 3. Market Structure & Support / Resistance
        print("\n3. MARKET STRUCTURE & SUPPORT / RESISTANCE")
        print("-" * 85)
        ns_str = f"₹{ms.nearest_support:,.2f} ({ms.distance_to_nearest_support_pct:.1f}% below)" if ms.nearest_support else "None"
        nr_str = f"₹{ms.nearest_resistance:,.2f} ({ms.distance_to_nearest_resistance_pct:.1f}% above)" if ms.nearest_resistance else "None"
        print(f"Nearest Support     : {ns_str}")
        print(f"Nearest Resistance  : {nr_str}")
        print(f"Structural Range    : 126D Low ₹{ms.key_swing_low:,.2f}  <--->  126D High ₹{ms.key_swing_high:,.2f}")

        if ms.support_zones:
            print("Detected Support Zones:")
            for z in ms.support_zones:
                print(f"  • {z.level_type:16s}: ₹{z.price_low:,.2f} - ₹{z.price_high:,.2f} (Significance: {z.significance_score*100:.0f}%)")
        if ms.resistance_zones:
            print("Detected Resistance Zones:")
            for z in ms.resistance_zones:
                print(f"  • {z.level_type:16s}: ₹{z.price_low:,.2f} - ₹{z.price_high:,.2f} (Significance: {z.significance_score*100:.0f}%)")

        # 4. Pattern & Relationship Model
        print("\n4. PATTERN & RELATIONSHIP MODEL (Sequence Learning)")
        print("-" * 85)
        print(f"Detected Pattern    : {pat.detected_configuration}")
        print(f"Forward Direction   : P(Upward 20D) = {pat.probability_upward_20d*100:.1f}% | P(Downward 20D) = {pat.probability_downward_20d*100:.1f}%")
        print(f"Historical Matches  : {pat.historical_match_count} similar historical sequence periods identified")
        print(f"Expected 20D Return : Mean: {pat.expected_return_20d*100:+.2f}% | Median: {pat.median_return_20d*100:+.2f}% | Std Dev: {pat.return_standard_deviation_20d*100:.2f}%")
        print(f"Pattern Confidence  : {pat.confidence*100:.1f}%")
        if pat.top_historical_matches:
            print("Top Historical Similar Configurations:")
            for m in pat.top_historical_matches:
                print(f"  • {m.historical_date}: Similarity {m.similarity_score*100:.1f}% -> Forward +5D: {m.subsequent_5d_return*100:+.2f}%, +20D: {m.subsequent_20d_return*100:+.2f}%, +60D: {m.subsequent_60d_return*100:+.2f}%")

        # 5. Baseline Probabilistic Price Path Forecast
        print("\n5. BASELINE PRICE FORECAST (GBM)")
        print("-" * 85)
        print(f"Model Architecture  : {kr.model_version}")
        print(f"Horizon             : {kr.forecast_horizon_days} Trading Days")
        print(f"Current Base Price  : ₹{kr.current_price:,.2f}")
        print(f"Projected Terminal  : ₹{kr.projected_price_terminal:,.2f} ({kr.expected_forward_return_pct:+.2f}% median path return)")
        print(f"10th-90th Interval  : ₹{kr.lower_bound_terminal_10th:,.2f} to ₹{kr.upper_bound_terminal_90th:,.2f}")
        print(f"Uncertainty Score   : {kr.uncertainty_score:.2f} / 1.00 ({'Low Dispersion' if kr.uncertainty_score < 0.35 else 'Moderate Uncertainty' if kr.uncertainty_score < 0.65 else 'Wide Dispersion Band'})")
        if kr.forecast_path:
            print("\nForecast Trajectory Sample (Milestones):")
            for idx in [0, len(kr.forecast_path)//4, len(kr.forecast_path)//2, (3*len(kr.forecast_path))//4, len(kr.forecast_path)-1]:
                pt = kr.forecast_path[idx]
                print(f"  Day {pt.step:2d} ({pt.forecast_date}): Median ₹{pt.median_bound_50th:,.2f} (10th: ₹{pt.lower_bound_10th:,.2f} | 90th: ₹{pt.upper_bound_90th:,.2f})")

        # 6. Technical Synthesis & Evidence
        print("\n6. TECHNICAL SYNTHESIS & CONFLICT ANALYSIS")
        print("-" * 85)
        print(f"Headline Condition  : {syn.headline_condition}")
        print(f"Overall Tech Bias   : {syn.overall_technical_bias}")
        print(f"Evidence Consistency: {syn.evidence_consistency_score*100:.0f}% Agreement")
        print(f"Expected Behavior   : {syn.expected_future_behavior}")

        print("\nSupporting Technical Evidence:")
        for ev in syn.supporting_evidence:
            print(f"  ✓ {ev}")

        if syn.conflicting_evidence:
            print("\nConflicting / Diverging Technical Evidence:")
            for ev in syn.conflicting_evidence:
                print(f"  ⚠ {ev}")
        else:
            print("\nConflicting / Diverging Technical Evidence: None detected across indicator, pattern, and forecast layers.")

        print("\nKey Technical Risks:")
        for rk in syn.key_technical_risks:
            print(f"  ⚡ {rk}")

        print(f"\nUncertainty Assessment: {syn.uncertainty_assessment}")

        # 7. Machine-Readable Chart Data Payload Summary
        cd = report.chart_data
        print("\n7. FRONTEND CHART DATA PAYLOAD")
        print("-" * 85)
        print(f"Historical Candles  : {len(cd.dates)} records (Open, High, Low, Close, Volume, EMAs)")
        print(f"Forecast Steps      : {len(cd.forecast_dates)} future candles with 10th/50th/90th percentile bands")
        print(f"Support Lines       : {[round(p, 2) for p in cd.support_lines]}")
        print(f"Resistance Lines    : {[round(p, 2) for p in cd.resistance_lines]}")

        print("\n" + "=" * 85)
        print("✓ Technical Analysis Agent execution completed successfully.")
        print("=" * 85)

    finally:
        agent.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "TCS"
    horizon = int(sys.argv[2]) if len(sys.argv) > 2 else 21
    verify_technical_agent(symbol=symbol, horizon=horizon)


if __name__ == "__main__":
    main()
