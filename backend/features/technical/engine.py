"""
Technical Feature Engine

Vectorized calculation engine for the 14 approved technical features.
Enforces strict deterministic calculations with zero lookahead bias.
"""

import numpy as np
import pandas as pd


class TechnicalFeatureEngine:
    """
    Computes deterministic technical features from OHLCV DataFrame.
    DataFrame must contain columns: ['candle_datetime', 'open_price', 'high_price', 'low_price', 'close_price', 'volume']
    sorted in ascending chronological order.
    """

    @classmethod
    def compute_features(cls, df: pd.DataFrame, calculation_version: str = "v1") -> pd.DataFrame:
        """
        Compute all 14 technical features for the input OHLCV DataFrame.
        Returns a DataFrame containing the calculated features indexed by candle_datetime.
        """
        if df.empty:
            return pd.DataFrame()

        df = df.copy()

        # Ensure correct numeric types
        close = df["close_price"].astype(float)
        high = df["high_price"].astype(float)
        low = df["low_price"].astype(float)
        volume = df["volume"].astype(float) if "volume" in df.columns else pd.Series(0, index=df.index)

        n_rows = len(df)
        features = pd.DataFrame(index=df.index)
        features["feature_datetime"] = df["candle_datetime"]

        # ----------------------------------------------------
        # 1. Trend Features (5)
        # ----------------------------------------------------
        ema20 = close.ewm(span=20, adjust=False).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        ema200 = close.ewm(span=200, adjust=False).mean()

        features["price_vs_ema20"] = (close / ema20) - 1.0
        features["price_vs_ema50"] = (close / ema50) - 1.0
        features["price_vs_ema200"] = (close / ema200) - 1.0
        features["ema20_vs_ema50"] = (ema20 / ema50) - 1.0
        features["ema50_vs_ema200"] = (ema50 / ema200) - 1.0

        # Enforce warm-up masks
        if n_rows < 20:
            features["price_vs_ema20"] = np.nan
        else:
            features.iloc[:19, features.columns.get_loc("price_vs_ema20")] = np.nan

        if n_rows < 50:
            features["price_vs_ema50"] = np.nan
            features["ema20_vs_ema50"] = np.nan
        else:
            features.iloc[:49, features.columns.get_loc("price_vs_ema50")] = np.nan
            features.iloc[:49, features.columns.get_loc("ema20_vs_ema50")] = np.nan

        if n_rows < 200:
            features["price_vs_ema200"] = np.nan
            features["ema50_vs_ema200"] = np.nan
        else:
            features.iloc[:199, features.columns.get_loc("price_vs_ema200")] = np.nan
            features.iloc[:199, features.columns.get_loc("ema50_vs_ema200")] = np.nan

        # ----------------------------------------------------
        # 2. Momentum Features (5)
        # ----------------------------------------------------
        features["return_5d"] = close.pct_change(5)
        features["return_20d"] = close.pct_change(20)
        features["return_60d"] = close.pct_change(60)

        # Wilder's RSI(14)
        delta = close.diff()
        gain = delta.clip(lower=0.0)
        loss = -delta.clip(upper=0.0)

        avg_gain = gain.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()

        rs = avg_gain / avg_loss.replace(0.0, np.nan)
        rsi = 100.0 - (100.0 / (1.0 + rs))
        # Handle zero loss edge case
        rsi = rsi.where(avg_loss != 0.0, 100.0)
        # Handle zero gain edge case
        rsi = rsi.where(avg_gain != 0.0, 0.0)
        # Mask pre-14 periods
        if n_rows < 14:
            rsi[:] = np.nan
        else:
            rsi.iloc[:14] = np.nan

        features["rsi_14"] = rsi

        # MACD Histogram (12, 26, 9)
        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()
        macd_line = ema12 - ema26
        signal_line = macd_line.ewm(span=9, adjust=False).mean()
        macd_hist = macd_line - signal_line

        if n_rows < 34:
            macd_hist[:] = np.nan
        else:
            macd_hist.iloc[:33] = np.nan

        features["macd_histogram"] = macd_hist

        # ----------------------------------------------------
        # 3. Volatility & Risk Features (3)
        # ----------------------------------------------------
        prev_close = close.shift(1)
        tr1 = high - low
        tr2 = (high - prev_close).abs()
        tr3 = (low - prev_close).abs()
        true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        atr14 = true_range.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
        if n_rows < 14:
            atr14[:] = np.nan
        else:
            atr14.iloc[:14] = np.nan

        features["atr_pct"] = atr14 / close

        # 20-Day Annualized Realized Volatility
        daily_ret = close.pct_change(1)
        features["volatility_20d"] = daily_ret.rolling(window=20, min_periods=20).std(ddof=1) * np.sqrt(252)

        # 252-Day Drawdown from Peak
        rolling_peak_252 = close.rolling(window=252, min_periods=252).max()
        features["drawdown_252d"] = (close / rolling_peak_252) - 1.0

        # ----------------------------------------------------
        # 4. Volume Feature (1)
        # ----------------------------------------------------
        volume_sma20 = volume.rolling(window=20, min_periods=20).mean()
        vol_ratio = volume / volume_sma20.replace(0.0, np.nan)
        features["volume_ratio_20d"] = vol_ratio

        # Audit & Version metadata
        features["calculation_version"] = calculation_version

        # Round numeric features to 6 decimals for storage consistency
        num_cols = [
            "price_vs_ema20", "price_vs_ema50", "price_vs_ema200", "ema20_vs_ema50", "ema50_vs_ema200",
            "return_5d", "return_20d", "return_60d", "rsi_14", "macd_histogram",
            "atr_pct", "volatility_20d", "drawdown_252d", "volume_ratio_20d"
        ]
        for col in num_cols:
            features[col] = features[col].round(6)

        return features
