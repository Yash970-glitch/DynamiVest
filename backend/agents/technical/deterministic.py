"""
Deterministic Technical Feature Analyzer

Analyzes precomputed technical features from the Technical Feature Store:
- Trend and EMA alignment
- Short, medium, and long-term returns
- RSI momentum & threshold zones
- MACD histogram expansion/contraction regimes
- Realized volatility, ATR, and drawdown states
- Volume ratio & institutional activity signals
"""

from typing import Dict, Any, Optional, Tuple, List
import pandas as pd
import numpy as np

from backend.agents.technical.schema import TechnicalState, IndicatorEvidence


class DeterministicTechnicalAnalyzer:
    """
    Evaluates rule-based technical confluence across all 14 standard technical features.
    """

    @classmethod
    def analyze(cls, df_features: pd.DataFrame, df_prices: pd.DataFrame) -> Tuple[TechnicalState, IndicatorEvidence]:
        """
        Analyze the latest technical features and candle history.
        """
        if df_features.empty:
            raise ValueError("Technical features DataFrame is empty.")

        latest = df_features.iloc[-1]
        prev = df_features.iloc[-2] if len(df_features) > 1 else latest

        # Extract values
        p_ema20 = cls._get_float(latest.get("price_vs_ema20"))
        p_ema50 = cls._get_float(latest.get("price_vs_ema50"))
        p_ema200 = cls._get_float(latest.get("price_vs_ema200"))
        ema20_50 = cls._get_float(latest.get("ema20_vs_ema50"))
        ema50_200 = cls._get_float(latest.get("ema50_vs_ema200"))

        ret_5d = cls._get_float(latest.get("return_5d"))
        ret_20d = cls._get_float(latest.get("return_20d"))
        ret_60d = cls._get_float(latest.get("return_60d"))

        rsi = cls._get_float(latest.get("rsi_14"))
        macd_hist = cls._get_float(latest.get("macd_histogram"))
        prev_macd_hist = cls._get_float(prev.get("macd_histogram"))

        atr_pct = cls._get_float(latest.get("atr_pct"))
        vol_20d = cls._get_float(latest.get("volatility_20d"))
        dd_252d = cls._get_float(latest.get("drawdown_252d"))
        vol_ratio = cls._get_float(latest.get("volume_ratio_20d"))

        # 1. EMA Stack Order & Trend Classification
        ema_stack = "Mixed / Transition"
        if p_ema20 is not None and p_ema50 is not None and p_ema200 is not None:
            if p_ema20 > 0 and p_ema50 > 0 and p_ema200 > 0 and (ema20_50 or 0) > 0 and (ema50_200 or 0) > 0:
                ema_stack = "Bullish Alignment (P > EMA20 > EMA50 > EMA200)"
                trend_state = "Strong Uptrend"
            elif p_ema20 > 0 and p_ema50 > 0:
                trend_state = "Weak Uptrend"
            elif p_ema20 < 0 and p_ema50 < 0 and p_ema200 < 0 and (ema20_50 or 0) < 0 and (ema50_200 or 0) < 0:
                ema_stack = "Bearish Alignment (P < EMA20 < EMA50 < EMA200)"
                trend_state = "Strong Downtrend"
            elif p_ema20 < 0 and p_ema50 < 0:
                trend_state = "Weak Downtrend"
            else:
                trend_state = "Rangebound / Consolidation"
        else:
            trend_state = "Insufficient History"

        # 2. RSI State
        if rsi is None:
            rsi_state = "Neutral"
        elif rsi >= 70.0:
            rsi_state = f"Overbought ({rsi:.1f})"
        elif rsi >= 55.0:
            rsi_state = f"Bullish Momentum ({rsi:.1f})"
        elif rsi >= 45.0:
            rsi_state = f"Neutral ({rsi:.1f})"
        elif rsi >= 30.0:
            rsi_state = f"Bearish Momentum ({rsi:.1f})"
        else:
            rsi_state = f"Oversold ({rsi:.1f})"

        # 3. MACD Histogram Regime
        if macd_hist is None:
            macd_regime = "Neutral"
        elif macd_hist > 0:
            if prev_macd_hist is not None and macd_hist >= prev_macd_hist:
                macd_regime = "Expanding Bullish"
            else:
                macd_regime = "Contracting Bullish (Weakening Momentum)"
        else:
            if prev_macd_hist is not None and macd_hist <= prev_macd_hist:
                macd_regime = "Expanding Bearish"
            else:
                macd_regime = "Contracting Bearish (Weakening Selling Pressure)"

        # 4. Momentum Regime Combined
        if rsi is not None and macd_hist is not None:
            if rsi >= 55 and macd_hist > 0:
                momentum_regime = "Strong Bullish"
            elif rsi >= 50 and macd_hist > 0:
                momentum_regime = "Moderate Bullish"
            elif rsi < 45 and macd_hist < 0:
                momentum_regime = "Strong Bearish"
            elif rsi <= 50 and macd_hist < 0:
                momentum_regime = "Moderate Bearish"
            else:
                momentum_regime = "Mixed / Diverging Momentum"
        else:
            momentum_regime = "Neutral"

        # 5. Volatility Regime
        if vol_20d is None:
            volatility_regime = "Normal Volatility"
        elif vol_20d < 0.15:
            volatility_regime = "Low / Contracting Volatility (<15% Ann.)"
        elif vol_20d <= 0.30:
            volatility_regime = "Normal Volatility (15-30% Ann.)"
        elif vol_20d <= 0.50:
            volatility_regime = "High / Expanding Volatility (30-50% Ann.)"
        else:
            volatility_regime = "Extreme Volatility (>50% Ann.)"

        # 6. Volume State
        if vol_ratio is None:
            volume_state = "Normal Activity"
        elif vol_ratio >= 2.0:
            volume_state = f"Volume Climax / Spike ({vol_ratio:.2f}x 20d Avg)"
        elif vol_ratio >= 1.25:
            volume_state = f"High Accumulation / Activity ({vol_ratio:.2f}x 20d Avg)"
        elif vol_ratio >= 0.75:
            volume_state = f"Normal Volume ({vol_ratio:.2f}x 20d Avg)"
        else:
            volume_state = f"Low Volume / Contraction ({vol_ratio:.2f}x 20d Avg)"

        # 7. Drawdown State
        if dd_252d is None:
            drawdown_state = "Near Peak"
        else:
            abs_dd = abs(dd_252d)
            if abs_dd <= 0.05:
                drawdown_state = f"Near 52-Week High ({dd_252d*100:.1f}%)"
            elif abs_dd <= 0.15:
                drawdown_state = f"Moderate Pullback ({dd_252d*100:.1f}%)"
            elif abs_dd <= 0.30:
                drawdown_state = f"Deep Correction ({dd_252d*100:.1f}%)"
            else:
                drawdown_state = f"Severe Bear Market Drawdown ({dd_252d*100:.1f}%)"

        # Market Structure initial estimate from returns & EMAs
        if trend_state in ["Strong Uptrend", "Weak Uptrend"] and (ret_20d or 0) > 0:
            market_structure = "Higher Highs & Higher Lows (Uptrend Structure)"
        elif trend_state in ["Strong Downtrend", "Weak Downtrend"] and (ret_20d or 0) < 0:
            market_structure = "Lower Highs & Lower Lows (Downtrend Structure)"
        else:
            market_structure = "Consolidation / Rangebound Structure"

        technical_state = TechnicalState(
            trend_state=trend_state,
            market_structure=market_structure,
            momentum_regime=momentum_regime,
            volatility_regime=volatility_regime,
            volume_state=volume_state,
            drawdown_state=drawdown_state,
        )

        indicator_evidence = IndicatorEvidence(
            price_vs_ema20=p_ema20,
            price_vs_ema50=p_ema50,
            price_vs_ema200=p_ema200,
            ema20_vs_ema50=ema20_50,
            ema50_vs_ema200=ema50_200,
            ema_stack_order=ema_stack,
            return_5d=ret_5d,
            return_20d=ret_20d,
            return_60d=ret_60d,
            rsi_14=rsi,
            rsi_state=rsi_state,
            macd_histogram=macd_hist,
            macd_regime=macd_regime,
            atr_pct=atr_pct,
            volatility_20d=vol_20d,
            drawdown_252d=dd_252d,
            volume_ratio_20d=vol_ratio,
        )

        return technical_state, indicator_evidence

    @staticmethod
    def _get_float(val: Any) -> Optional[float]:
        if val is None or pd.isna(val):
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None
