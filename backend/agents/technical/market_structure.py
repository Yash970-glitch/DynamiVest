"""
Market Structure & Support/Resistance Analyzer

Algorithmically identifies:
- Swing Highs and Swing Lows (local extrema over rolling windows)
- Structural trend state (Higher Highs / Higher Lows vs Lower Highs / Lower Lows)
- Support & Resistance price zones with touch frequency & significance
- Nearest support/resistance distances and major structural boundary levels
"""

from typing import List, Optional, Tuple
import pandas as pd
import numpy as np

from backend.agents.technical.schema import (
    PriceLevelZone,
    SupportResistanceAnalysis,
)


class MarketStructureAnalyzer:
    """
    Analyzes price action structure and detects empirical support/resistance zones.
    """

    @classmethod
    def analyze(
        cls,
        df_prices: pd.DataFrame,
        lookback_candles: int = 126,
        window: int = 3,
        tolerance_pct: float = 0.015,
    ) -> SupportResistanceAnalysis:
        """
        Extract swing points and calculate support/resistance zones.
        """
        if df_prices.empty or len(df_prices) < 10:
            return SupportResistanceAnalysis()

        df = df_prices.tail(lookback_candles).copy().reset_index(drop=True)
        highs = df["high_price"].astype(float).values
        lows = df["low_price"].astype(float).values
        closes = df["close_price"].astype(float).values
        n = len(df)
        last_close = float(closes[-1])

        # 1. Detect Swing Highs and Swing Lows
        swing_highs = []
        swing_lows = []

        for i in range(window, n - window):
            # Swing High
            if highs[i] == max(highs[i - window : i + window + 1]):
                swing_highs.append(highs[i])
            # Swing Low
            if lows[i] == min(lows[i - window : i + window + 1]):
                swing_lows.append(lows[i])

        if not swing_highs:
            swing_highs = [float(np.max(highs))]
        if not swing_lows:
            swing_lows = [float(np.min(lows))]

        key_swing_high = float(np.max(highs))
        key_swing_low = float(np.min(lows))

        # 2. Cluster Swings into Support and Resistance Zones
        support_clusters = cls._cluster_levels([p for p in swing_lows if p <= last_close * 1.01], tolerance_pct)
        resistance_clusters = cls._cluster_levels([p for p in swing_highs if p >= last_close * 0.99], tolerance_pct)

        # Build Support Zones
        support_zones: List[PriceLevelZone] = []
        for level, count, p_min, p_max in sorted(support_clusters, key=lambda x: x[0], reverse=True)[:4]:
            strength = min(1.0, count * 0.35)
            level_type = "Major Support" if strength >= 0.70 else "Minor Support"
            support_zones.append(
                PriceLevelZone(
                    level_type=level_type,
                    price_low=round(p_min, 2),
                    price_high=round(p_max, 2),
                    significance_score=round(strength, 2),
                    description=f"{level_type} around ₹{level:.2f} ({count} historical touches)",
                )
            )

        # Build Resistance Zones
        resistance_zones: List[PriceLevelZone] = []
        for level, count, p_min, p_max in sorted(resistance_clusters, key=lambda x: x[0])[:4]:
            strength = min(1.0, count * 0.35)
            level_type = "Major Resistance" if strength >= 0.70 else "Minor Resistance"
            resistance_zones.append(
                PriceLevelZone(
                    level_type=level_type,
                    price_low=round(p_min, 2),
                    price_high=round(p_max, 2),
                    significance_score=round(strength, 2),
                    description=f"{level_type} around ₹{level:.2f} ({count} historical touches)",
                )
            )

        # 3. Nearest Support and Resistance
        nearest_support = support_zones[0].price_high if support_zones else (key_swing_low if key_swing_low <= last_close else None)
        nearest_resistance = resistance_zones[0].price_low if resistance_zones else (key_swing_high if key_swing_high >= last_close else None)

        dist_support_pct = (
            ((last_close - nearest_support) / last_close) * 100.0 if (nearest_support and last_close > 0) else None
        )
        dist_resistance_pct = (
            ((nearest_resistance - last_close) / last_close) * 100.0 if (nearest_resistance and last_close > 0) else None
        )

        return SupportResistanceAnalysis(
            support_zones=support_zones,
            resistance_zones=resistance_zones,
            nearest_support=round(nearest_support, 2) if nearest_support is not None else None,
            nearest_resistance=round(nearest_resistance, 2) if nearest_resistance is not None else None,
            distance_to_nearest_support_pct=round(dist_support_pct, 2) if dist_support_pct is not None else None,
            distance_to_nearest_resistance_pct=round(dist_resistance_pct, 2) if dist_resistance_pct is not None else None,
            key_swing_high=round(key_swing_high, 2),
            key_swing_low=round(key_swing_low, 2),
        )

    @classmethod
    def _cluster_levels(cls, levels: List[float], tolerance_pct: float) -> List[Tuple[float, int, float, float]]:
        """
        Group nearby price levels into representative clusters.
        Returns list of tuples: (center_price, touch_count, min_price, max_price).
        """
        if not levels:
            return []

        sorted_levels = sorted(levels)
        clusters: List[List[float]] = []

        for lvl in sorted_levels:
            matched = False
            for group in clusters:
                avg = sum(group) / len(group)
                if abs(lvl - avg) / avg <= tolerance_pct:
                    group.append(lvl)
                    matched = True
                    break
            if not matched:
                clusters.append([lvl])

        results = []
        for group in clusters:
            center = float(np.mean(group))
            count = len(group)
            results.append((center, count, float(min(group)), float(max(group))))

        return results
