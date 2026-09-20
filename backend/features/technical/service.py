"""
Technical Feature Service

Provides query APIs and structured feature interpretations for the Technical Agent,
Risk Agent, Portfolio Agent, and downstream reasoning systems.
"""

from typing import Any, Dict, List, Optional
from backend.database.connection import get_connection


class TechnicalFeatureService:

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()

    def get_latest_features(self, symbol: str, timeframe: str = "1d") -> Optional[Dict[str, Any]]:
        """
        Retrieve the latest precomputed technical features and qualitative regime interpretations
        for a given company symbol.
        """
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                SELECT
                    c.company_id,
                    c.symbol,
                    c.company_name,
                    tf.feature_datetime,
                    tf.timeframe,
                    tf.price_vs_ema20,
                    tf.price_vs_ema50,
                    tf.price_vs_ema200,
                    tf.ema20_vs_ema50,
                    tf.ema50_vs_ema200,
                    tf.return_5d,
                    tf.return_20d,
                    tf.return_60d,
                    tf.rsi_14,
                    tf.macd_histogram,
                    tf.atr_pct,
                    tf.volatility_20d,
                    tf.drawdown_252d,
                    tf.volume_ratio_20d,
                    tf.calculation_version
                FROM technical_features tf
                JOIN companies c ON tf.company_id = c.company_id
                WHERE c.symbol = %s AND tf.timeframe = %s
                ORDER BY tf.feature_datetime DESC
                LIMIT 1;
                """,
                (symbol.strip().upper(), timeframe),
            )
            row = cursor.fetchone()

            if not row:
                return None

            (
                cid, sym, name, dt, tf,
                p_ema20, p_ema50, p_ema200, ema20_50, ema50_200,
                ret_5d, ret_20d, ret_60d, rsi14, macd_hist,
                atr_pct, vol_20d, dd_252d, vol_ratio_20d,
                ver
            ) = row

            # Derive qualitative regime interpretations
            trend_regime = self._interpret_trend(p_ema20, p_ema50, p_ema200, ema20_50, ema50_200)
            momentum_regime = self._interpret_momentum(rsi14, macd_hist, ret_20d)
            volatility_regime = self._interpret_volatility(vol_20d, atr_pct, dd_252d)
            volume_regime = self._interpret_volume(vol_ratio_20d)

            return {
                "symbol": sym,
                "company_name": name,
                "as_of_date": dt.strftime("%Y-%m-%d") if dt else None,
                "timeframe": tf,
                "calculation_version": ver,

                # 1. Trend
                "trend": {
                    "price_vs_ema20": float(p_ema20) if p_ema20 is not None else None,
                    "price_vs_ema50": float(p_ema50) if p_ema50 is not None else None,
                    "price_vs_ema200": float(p_ema200) if p_ema200 is not None else None,
                    "ema20_vs_ema50": float(ema20_50) if ema20_50 is not None else None,
                    "ema50_vs_ema200": float(ema50_200) if ema50_200 is not None else None,
                    "regime": trend_regime,
                },

                # 2. Momentum
                "momentum": {
                    "return_5d": float(ret_5d) if ret_5d is not None else None,
                    "return_20d": float(ret_20d) if ret_20d is not None else None,
                    "return_60d": float(ret_60d) if ret_60d is not None else None,
                    "rsi_14": float(rsi14) if rsi14 is not None else None,
                    "macd_histogram": float(macd_hist) if macd_hist is not None else None,
                    "regime": momentum_regime,
                },

                # 3. Volatility & Risk
                "volatility_risk": {
                    "atr_pct": float(atr_pct) if atr_pct is not None else None,
                    "volatility_20d": float(vol_20d) if vol_20d is not None else None,
                    "drawdown_252d": float(dd_252d) if dd_252d is not None else None,
                    "regime": volatility_regime,
                },

                # 4. Volume
                "volume": {
                    "volume_ratio_20d": float(vol_ratio_20d) if vol_ratio_20d is not None else None,
                    "regime": volume_regime,
                },
            }

        finally:
            cursor.close()

    @staticmethod
    def _interpret_trend(p_ema20, p_ema50, p_ema200, ema20_50, ema50_200) -> str:
        if p_ema200 is None:
            return "Insufficient History (< 200 Days)"

        p_200 = float(p_ema200)
        p_50 = float(p_ema50) if p_ema50 is not None else 0
        p_20 = float(p_ema20) if p_ema20 is not None else 0

        if p_200 > 0 and p_50 > 0 and p_20 > 0:
            return "Strong Uptrend (Above 20, 50, 200 EMA)"
        elif p_200 > 0:
            return "Moderate Uptrend (Above 200 EMA)"
        elif p_200 < 0 and p_50 < 0 and p_20 < 0:
            return "Strong Downtrend (Below 20, 50, 200 EMA)"
        elif p_200 < 0:
            return "Moderate Downtrend (Below 200 EMA)"
        return "Neutral / Consolidation"

    @staticmethod
    def _interpret_momentum(rsi14, macd_hist, ret_20d) -> str:
        if rsi14 is None:
            return "Neutral"

        rsi = float(rsi14)
        m_hist = float(macd_hist) if macd_hist is not None else 0

        if rsi >= 70:
            return "Overbought Momentum (RSI >= 70)"
        elif rsi <= 30:
            return "Oversold Momentum (RSI <= 30)"
        elif rsi > 55 and m_hist > 0:
            return "Bullish Momentum"
        elif rsi < 45 and m_hist < 0:
            return "Bearish Momentum"
        return "Neutral Momentum"

    @staticmethod
    def _interpret_volatility(vol_20d, atr_pct, dd_252d) -> str:
        if vol_20d is None or dd_252d is None:
            return "Moderate Volatility"

        vol = float(vol_20d)
        dd = float(dd_252d)

        desc = []
        if vol > 0.40:
            desc.append("High Realized Volatility (> 40%)")
        elif vol < 0.15:
            desc.append("Low Volatility (< 15%)")
        else:
            desc.append("Normal Volatility")

        if dd >= -0.05:
            desc.append("Trading Near 52-Week High")
        elif dd <= -0.25:
            desc.append("Deep Drawdown (> 25% off 52W High)")

        return " | ".join(desc)

    @staticmethod
    def _interpret_volume(vol_ratio_20d) -> str:
        if vol_ratio_20d is None:
            return "Average Volume"

        vr = float(vol_ratio_20d)
        if vr >= 2.0:
            return f"Heavy Volume Surge ({vr:.1f}x 20-Day Avg)"
        elif vr >= 1.25:
            return f"Above Average Volume ({vr:.1f}x 20-Day Avg)"
        elif vr <= 0.6:
            return f"Low Volume Consolidation ({vr:.1f}x 20-Day Avg)"
        return "Normal Volume Activity"

    def close(self):
        if not self._external_conn and self.connection:
            self.connection.close()
