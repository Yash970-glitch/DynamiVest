"""
Market Regime Engine - Quantitative Market State & Transition Dynamics

Explicitly decouples and quantifies:
1. Market Trend (NIFTY 50 vs 50-day & 200-day EMA, slope of 50 EMA)
2. Market Breadth (% of sectors above 50 EMA, positive 20-day returns)
3. Market Volatility (India VIX absolute level, trend, realized volatility)
4. Macro Stress (USD/INR depreciation velocity + Crude Oil spikes)
5. Overall Market Health (Composite score resolving internal divergences)

Classifies market into 4 internally consistent regimes:
- Bullish Expansion
- Bullish Consolidation / Rotational
- Volatile Pullback
- Systemic Risk-Off
"""

from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd
from backend.agents.market_sentiment.schema import MarketRegimeState


class MarketRegimeEngine:
    """Quantitative Market Regime Classifier & Evidence Decomposition Engine."""

    REGIMES = [
        "Bullish Expansion",
        "Bullish Consolidation / Rotational",
        "Volatile Pullback",
        "Systemic Risk-Off",
    ]

    def __init__(self):
        pass

    def evaluate_regime(
        self,
        prices_df: pd.DataFrame,
        sector_symbols: List[str],
        as_of_date: Optional[pd.Timestamp] = None,
    ) -> MarketRegimeState:
        """
        Calculates current market regime and transition dynamics with decoupled evidence breakdown.
        """
        df = prices_df.copy()
        if as_of_date is not None:
            df = df.loc[df.index <= as_of_date]

        if "NIF50" not in df.columns or len(df) < 50:
            return MarketRegimeState(
                regime_name="Bullish Consolidation / Rotational",
                trend_score=50.0,
                breadth_score=50.0,
                volatility_score=50.0,
                macro_stress_score=50.0,
                overall_market_health=50.0,
                regime_confidence=0.30,
                transition_probabilities={r: 0.25 for r in self.REGIMES},
                evidence_breakdown={"status": "Insufficient historical data for NIF50"},
                regime_characteristics_summary="Data coverage insufficient to establish regime confidence.",
            )

        nifty_series = df["NIF50"].dropna()
        latest_price = float(nifty_series.iloc[-1])

        # 1. PILLAR 1: MARKET TREND
        ema_20 = nifty_series.ewm(span=20, adjust=False).mean()
        ema_50 = nifty_series.ewm(span=50, adjust=False).mean()
        ema_200 = nifty_series.ewm(span=200, adjust=False).mean() if len(nifty_series) >= 200 else ema_50

        p_curr = latest_price
        e20_curr = float(ema_20.iloc[-1])
        e50_curr = float(ema_50.iloc[-1])
        e200_curr = float(ema_200.iloc[-1])

        e50_prev = float(ema_50.iloc[-10]) if len(ema_50) >= 10 else e50_curr
        e50_slope_pct = ((e50_curr - e50_prev) / e50_prev) * 100.0

        # Trend Score (0 to 100) based on continuous distance to EMAs
        dist_200_pct = ((p_curr - e200_curr) / e200_curr) * 100.0
        dist_50_pct = ((p_curr - e50_curr) / e50_curr) * 100.0

        if p_curr > e50_curr and e50_curr > e200_curr:
            trend_score = 75.0 + min(25.0, max(0.0, e50_slope_pct * 10.0))
        elif p_curr > e50_curr:
            trend_score = 60.0 + min(15.0, max(0.0, dist_50_pct * 2.0))
        elif abs(dist_200_pct) <= 2.5:
            # Hovering within 2.5% of 200 EMA -> Neutral consolidation zone
            trend_score = 50.0 + (dist_200_pct * 3.0) + (e50_slope_pct * 2.0)
            trend_score = max(35.0, min(65.0, trend_score))
        elif p_curr < e200_curr:
            # Genuinely broken below 200 EMA by > 2.5%
            trend_score = max(5.0, 35.0 + dist_200_pct * 3.0 + e50_slope_pct * 3.0)
        else:
            trend_score = max(20.0, 45.0 + dist_50_pct * 2.0)

        # 2. PILLAR 2: MARKET BREADTH
        valid_sectors = [s for s in sector_symbols if s in df.columns and len(df[s].dropna()) >= 20]
        breadth_above_50ema = 0.5
        breadth_20d_pos = 0.5
        if valid_sectors:
            above_50 = 0
            pos_20d = 0
            for sec in valid_sectors:
                s_series = df[sec].dropna()
                s_ema50 = s_series.ewm(span=50, adjust=False).mean().iloc[-1]
                if s_series.iloc[-1] > s_ema50:
                    above_50 += 1
                if len(s_series) >= 20:
                    r20 = (s_series.iloc[-1] - s_series.iloc[-20]) / s_series.iloc[-20]
                    if r20 > 0:
                        pos_20d += 1
            breadth_above_50ema = above_50 / len(valid_sectors)
            breadth_20d_pos = pos_20d / len(valid_sectors)

        # Breadth Score (0 to 100)
        breadth_score = (breadth_above_50ema * 0.6 + breadth_20d_pos * 0.4) * 100.0

        # 3. PILLAR 3: MARKET VOLATILITY
        vix_level = 14.0
        if "INDVIX" in df.columns and len(df["INDVIX"].dropna()) > 0:
            vix_series = df["INDVIX"].dropna()
            vix_level = float(vix_series.iloc[-1])

        # Realized 20-day annualized volatility of NIFTY 50
        nifty_ret = nifty_series.pct_change().dropna()
        realized_vol_20d = float(nifty_ret.tail(20).std() * np.sqrt(252) * 100.0) if len(nifty_ret) >= 20 else 14.0

        # Volatility Score (100 = Extremely calm & favorable, 0 = Panic)
        # VIX < 13 is very calm (score > 80), 13-17 is normal (50-80), 18-24 is elevated (25-50), >24 is fear (<25)
        vol_score = max(0.0, min(100.0, 100.0 - (vix_level - 10.0) * 4.5 - (realized_vol_20d - 10.0) * 2.0))

        # 4. PILLAR 4: MACRO STRESS
        usdinr_20d_ret = 0.0
        crude_20d_ret = 0.0
        if "USDINR" in df.columns and len(df["USDINR"].dropna()) >= 20:
            u_series = df["USDINR"].dropna()
            usdinr_20d_ret = float((u_series.iloc[-1] - u_series.iloc[-20]) / u_series.iloc[-20] * 100.0)
        if "CRUDEOIL" in df.columns and len(df["CRUDEOIL"].dropna()) >= 20:
            c_series = df["CRUDEOIL"].dropna()
            crude_20d_ret = float((c_series.iloc[-1] - c_series.iloc[-20]) / c_series.iloc[-20] * 100.0)

        # Macro Stress Score (0 = Calm, 100 = Extreme Stress)
        macro_stress_raw = 25.0 + max(0.0, usdinr_20d_ret * 8.0) + max(0.0, crude_20d_ret * 1.5)
        macro_stress_score = min(100.0, max(10.0, macro_stress_raw))

        # 5. OVERALL MARKET HEALTH SCORE (0 to 100)
        overall_health = (
            trend_score * 0.30
            + breadth_score * 0.35
            + vol_score * 0.20
            + (100.0 - macro_stress_score) * 0.15
        )

        # CLASSIFY INTERNALLY CONSISTENT REGIME
        if trend_score >= 65.0 and breadth_score >= 55.0 and vol_score >= 50.0 and macro_stress_score < 55.0:
            regime_name = "Bullish Expansion"
            confidence = min(0.92, max(0.65, (trend_score + breadth_score) / 200.0))
            summary = (
                f"Market exhibits robust upward trajectory (Trend: {trend_score:.1f}/100) "
                f"with strong breadth ({breadth_above_50ema*100:.0f}% sectors > 50 EMA) "
                f"and subdued volatility (VIX: {vix_level:.1f}). Macro conditions supportive."
            )
        elif breadth_score >= 45.0 and vol_score >= 45.0 and (p_curr > e200_curr or abs(dist_200_pct) <= 3.0):
            # Healthy breadth + calm volatility + within consolidation range of moving averages
            regime_name = "Bullish Consolidation / Rotational"
            confidence = min(0.88, max(0.60, breadth_score / 100.0))
            summary = (
                f"Consolidation / rotational regime. While benchmark trend is paused (Trend: {trend_score:.1f}/100), "
                f"broad sector breadth remains healthy ({breadth_above_50ema*100:.0f}% > 50 EMA) "
                f"and volatility is subdued (VIX: {vix_level:.1f}). This reflects an orderly rotation, not systemic risk-off."
            )
        elif vol_score < 40.0 or macro_stress_score > 60.0:
            regime_name = "Volatile Pullback"
            confidence = min(0.85, max(0.55, (100.0 - vol_score) / 100.0))
            summary = (
                f"Elevated tactical volatility (VIX: {vix_level:.1f}) and macro pressures (Crude 20D: {crude_20d_ret:+.1f}%, "
                f"USD/INR 20D: {usdinr_20d_ret:+.1f}%) driving a volatile pullback, though long-term structure remains intact."
            )
        else:
            # Genuine Systemic Risk-Off: Breakdown across trend, breadth, and volatility
            regime_name = "Systemic Risk-Off"
            confidence = min(0.90, max(0.65, (100.0 - overall_health) / 100.0))
            summary = (
                f"Systemic risk-off regime. Broad breakdown across moving averages (Trend: {trend_score:.1f}/100), "
                f"narrow sector participation (Breadth: {breadth_score:.1f}/100), and heightened volatility stress."
            )

        # Transition Probabilities
        transition_probs = self._calculate_transition_probabilities(regime_name, overall_health, vol_score)

        evidence = {
            "nifty_close": round(latest_price, 2),
            "nifty_ema_50": round(e50_curr, 2),
            "nifty_ema_200": round(e200_curr, 2),
            "sectors_above_50ema_pct": round(breadth_above_50ema * 100.0, 1),
            "sectors_positive_20d_pct": round(breadth_20d_pos * 100.0, 1),
            "india_vix": round(vix_level, 2),
            "realized_vol_20d_annualized": round(realized_vol_20d, 1),
            "usdinr_20d_return_pct": round(usdinr_20d_ret, 2),
            "crude_oil_20d_return_pct": round(crude_20d_ret, 2),
            "transition_probability_method": "Heuristic table keyed on regime and health; not estimated from historical regime frequencies.",
        }

        return MarketRegimeState(
            regime_name=regime_name,
            trend_score=round(trend_score, 1),
            breadth_score=round(breadth_score, 1),
            volatility_score=round(vol_score, 1),
            macro_stress_score=round(macro_stress_score, 1),
            overall_market_health=round(overall_health, 1),
            regime_confidence=round(confidence, 2),
            transition_probabilities=transition_probs,
            evidence_breakdown=evidence,
            regime_characteristics_summary=summary,
        )

    def _calculate_transition_probabilities(
        self, current_regime: str, health: float, vol_score: float
    ) -> Dict[str, float]:
        """Calculates probabilistic state transitions to next monthly phase based on current health."""
        if current_regime == "Bullish Expansion":
            return {
                "Bullish Expansion": 0.68,
                "Bullish Consolidation / Rotational": 0.22,
                "Volatile Pullback": 0.08,
                "Systemic Risk-Off": 0.02,
            }
        elif current_regime == "Bullish Consolidation / Rotational":
            if health >= 60.0:
                return {
                    "Bullish Expansion": 0.40,
                    "Bullish Consolidation / Rotational": 0.45,
                    "Volatile Pullback": 0.12,
                    "Systemic Risk-Off": 0.03,
                }
            return {
                "Bullish Expansion": 0.25,
                "Bullish Consolidation / Rotational": 0.50,
                "Volatile Pullback": 0.18,
                "Systemic Risk-Off": 0.07,
            }
        elif current_regime == "Volatile Pullback":
            return {
                "Bullish Expansion": 0.15,
                "Bullish Consolidation / Rotational": 0.45,
                "Volatile Pullback": 0.25,
                "Systemic Risk-Off": 0.15,
            }
        else:  # Systemic Risk-Off
            return {
                "Systemic Risk-Off": 0.55,
                "Volatile Pullback": 0.25,
                "Bullish Consolidation / Rotational": 0.15,
                "Bullish Expansion": 0.05,
            }
