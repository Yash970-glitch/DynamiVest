"""
Technical Features Verification Inspector

Displays clean, human-readable precomputed technical features and regime
interpretations stored in the Technical Feature Store for any company.

Usage:
    .venv/bin/python -m scripts.verify_technical_features [SYMBOL]
    (defaults to TCS if no symbol provided)
"""

import sys
from backend.features.technical.service import TechnicalFeatureService


def format_pct(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val * 100:+.2f}%"


def format_ratio(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val:.2f}x"


def format_val(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val:.2f}"


def verify_symbol(symbol: str = "TCS"):
    symbol = symbol.strip().upper()
    service = TechnicalFeatureService()

    try:
        data = service.get_latest_features(symbol=symbol)

        if not data:
            print(f"❌ No precomputed technical features found for '{symbol}'.")
            print(f"   Run: .venv/bin/python -m scripts.compute_company_technical_features {symbol}")
            return

        print("=" * 70)
        print(f"{data['symbol']} — TECHNICAL FEATURE STORE VERIFICATION ({data['company_name']})")
        print("=" * 70)
        print(f"As-of Date          : {data['as_of_date']}")
        print(f"Timeframe           : {data['timeframe']}")
        print(f"Calculation Version : {data['calculation_version']}")
        print("-" * 70)

        # 1. Trend
        trend = data["trend"]
        print("\n1. TREND REGIME")
        print("-" * 70)
        print(f"Regime Assessment   : {trend['regime']}")
        print(f"Price vs EMA 20     : {format_pct(trend['price_vs_ema20'])}")
        print(f"Price vs EMA 50     : {format_pct(trend['price_vs_ema50'])}")
        print(f"Price vs EMA 200    : {format_pct(trend['price_vs_ema200'])}")
        print(f"EMA 20 vs EMA 50    : {format_pct(trend['ema20_vs_ema50'])}")
        print(f"EMA 50 vs EMA 200   : {format_pct(trend['ema50_vs_ema200'])}")

        # 2. Momentum
        mom = data["momentum"]
        print("\n2. MOMENTUM REGIME")
        print("-" * 70)
        print(f"Regime Assessment   : {mom['regime']}")
        print(f"RSI (14-Period)     : {format_val(mom['rsi_14'])}")
        print(f"MACD Histogram      : {format_val(mom['macd_histogram'])}")
        print(f"5-Day Return        : {format_pct(mom['return_5d'])}")
        print(f"20-Day Return (~1M) : {format_pct(mom['return_20d'])}")
        print(f"60-Day Return (~3M) : {format_pct(mom['return_60d'])}")

        # 3. Volatility & Risk
        vol = data["volatility_risk"]
        print("\n3. VOLATILITY & RISK")
        print("-" * 70)
        print(f"Regime Assessment   : {vol['regime']}")
        print(f"ATR % of Price (14) : {format_pct(vol['atr_pct'])}")
        print(f"Realized Vol (20D)  : {format_pct(vol['volatility_20d'])} (Annualized)")
        print(f"Drawdown (252D Peak): {format_pct(vol['drawdown_252d'])}")

        # 4. Volume
        volume = data["volume"]
        print("\n4. VOLUME REGIME")
        print("-" * 70)
        print(f"Regime Assessment   : {volume['regime']}")
        print(f"Volume Ratio (20D)  : {format_ratio(volume['volume_ratio_20d'])}")

        print()
        print("=" * 70)
        print("✓ Technical feature extraction and verification complete.")
        print("=" * 70)

    finally:
        service.close()


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else "TCS"
    verify_symbol(symbol)


if __name__ == "__main__":
    main()
