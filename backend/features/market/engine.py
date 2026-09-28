"""
Market Feature Engine

Vectorized calculation engine for the 21 approved V1 Market Features:
14 index-level features (Returns, Trend, Volatility & Risk) and
6 cross-index aggregate breadth features.

Strictly deterministic calculations with zero lookahead bias.
"""

from typing import Dict, List, Optional
import numpy as np
import pandas as pd


class MarketFeatureEngine:
    """
    Computes deterministic market features from index OHLCV time series
    and calculates cross-index market breadth across all equity indexes.
    """

    @classmethod
    def compute_index_features(
        cls,
        df_index_prices: pd.DataFrame,
        index_id: Optional[int] = None,
        timeframe: str = "1d",
        calculation_version: str = "v1"
    ) -> pd.DataFrame:
        """
        Compute the 14 index-level market features for an individual index.
        Input DataFrame must contain:
        ['candle_datetime', 'open_price', 'high_price', 'low_price', 'close_price']
        sorted chronologically ascending.
        """
        if df_index_prices.empty:
            return pd.DataFrame()

        df = df_index_prices.sort_values("candle_datetime").reset_index(drop=True).copy()

        close = df["close_price"].astype(float)
        high = df["high_price"].astype(float)
        low = df["low_price"].astype(float)
        n_rows = len(df)

        features = pd.DataFrame(index=df.index)
        if index_id is not None:
            features["index_id"] = int(index_id)
        elif "index_id" in df.columns:
            features["index_id"] = df["index_id"].values
        else:
            features["index_id"] = np.nan

        features["timeframe"] = timeframe
        features["feature_datetime"] = df["candle_datetime"].values

        # ====================================================
        # A. Market Returns (5)
        # ====================================================
        features["market_return_1d"] = close.pct_change(1)
        features["market_return_5d"] = close.pct_change(5)
        features["market_return_21d"] = close.pct_change(21)
        features["market_return_63d"] = close.pct_change(63)
        features["market_return_126d"] = close.pct_change(126)

        # Enforce explicit warm-up masks for returns
        if n_rows < 2:
            features["market_return_1d"] = np.nan
        else:
            features.iloc[:1, features.columns.get_loc("market_return_1d")] = np.nan

        if n_rows < 6:
            features["market_return_5d"] = np.nan
        else:
            features.iloc[:5, features.columns.get_loc("market_return_5d")] = np.nan

        if n_rows < 22:
            features["market_return_21d"] = np.nan
        else:
            features.iloc[:21, features.columns.get_loc("market_return_21d")] = np.nan

        if n_rows < 64:
            features["market_return_63d"] = np.nan
        else:
            features.iloc[:63, features.columns.get_loc("market_return_63d")] = np.nan

        if n_rows < 127:
            features["market_return_126d"] = np.nan
        else:
            features.iloc[:126, features.columns.get_loc("market_return_126d")] = np.nan

        # ====================================================
        # B. Market Trend (5)
        # ====================================================
        ema20 = close.ewm(span=20, adjust=False).mean()
        ema50 = close.ewm(span=50, adjust=False).mean()
        ema200 = close.ewm(span=200, adjust=False).mean()

        features["price_vs_ema20"] = (close / ema20) - 1.0
        features["price_vs_ema50"] = (close / ema50) - 1.0
        features["price_vs_ema200"] = (close / ema200) - 1.0
        features["ema20_vs_ema50"] = (ema20 / ema50) - 1.0
        features["ema50_vs_ema200"] = (ema50 / ema200) - 1.0

        # Enforce trend warm-up masks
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

        # ====================================================
        # C. Volatility & Risk (4)
        # ====================================================
        daily_ret = close.pct_change(1)
        features["market_volatility_20d"] = (
            daily_ret.rolling(window=20, min_periods=20).std(ddof=1) * np.sqrt(252)
        )
        features["market_volatility_60d"] = (
            daily_ret.rolling(window=60, min_periods=60).std(ddof=1) * np.sqrt(252)
        )

        # Wilder's 14-period ATR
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

        features["market_atr_pct"] = atr14 / close

        # 252-day Rolling Drawdown (negative value)
        rolling_peak_252 = close.rolling(window=252, min_periods=252).max()
        features["market_drawdown_252d"] = (close / rolling_peak_252) - 1.0

        # ====================================================
        # Metadata & Rounding
        # ====================================================
        features["calculation_version"] = calculation_version

        # Clean infs and round to 6 decimals
        features = features.replace([np.inf, -np.inf], np.nan)
        feature_cols = [
            "market_return_1d", "market_return_5d", "market_return_21d", "market_return_63d", "market_return_126d",
            "price_vs_ema20", "price_vs_ema50", "price_vs_ema200", "ema20_vs_ema50", "ema50_vs_ema200",
            "market_volatility_20d", "market_volatility_60d", "market_atr_pct", "market_drawdown_252d"
        ]
        for col in feature_cols:
            features[col] = features[col].round(6)

        return features

    @classmethod
    def compute_breadth_features(
        cls,
        df_all_index_features: pd.DataFrame,
        df_market_indexes: Optional[pd.DataFrame] = None,
        min_valid_indexes: int = 5,
        timeframe: str = "1d",
        calculation_version: str = "v1"
    ) -> pd.DataFrame:
        """
        Compute the 6 cross-index market breadth features aggregated across
        all active equity indexes for each date.

        Excludes volatility index (INDVIX) from equity directional breadth.
        """
        if df_all_index_features.empty:
            return pd.DataFrame()

        df = df_all_index_features.copy()

        # If index metadata is provided, filter out non-equity indexes like INDVIX
        if df_market_indexes is not None and not df_market_indexes.empty:
            equity_ids = df_market_indexes[
                (df_market_indexes["index_symbol"] != "INDVIX") &
                (df_market_indexes["index_type"] == "equity")
            ]["index_id"].tolist()
            if equity_ids and "index_id" in df.columns:
                df = df[df["index_id"].isin(equity_ids)]

        # Group by feature_datetime and compute cross-sectional metrics
        breadth_records = []
        grouped = df.groupby("feature_datetime")

        total_universe_size = df["index_id"].nunique() if "index_id" in df.columns else len(grouped)

        for dt, grp in grouped:
            valid_idx_cnt = len(grp)

            # Helper for % positive returns
            def _calc_pct_pos(col_name: str) -> Optional[float]:
                series = grp[col_name].dropna()
                if len(series) < min_valid_indexes:
                    return np.nan
                pos_cnt = (series > 0.0).sum()
                return float(pos_cnt / len(series))

            # Helper for % above EMA (price_vs_ema > 0)
            def _calc_pct_above_ema(col_name: str) -> Optional[float]:
                series = grp[col_name].dropna()
                if len(series) < min_valid_indexes:
                    return np.nan
                above_cnt = (series > 0.0).sum()
                return float(above_cnt / len(series))

            rec = {
                "timeframe": timeframe,
                "feature_datetime": dt,
                "indexes_positive_1d_pct": _calc_pct_pos("market_return_1d"),
                "indexes_positive_5d_pct": _calc_pct_pos("market_return_5d"),
                "indexes_positive_21d_pct": _calc_pct_pos("market_return_21d"),
                "indexes_positive_63d_pct": _calc_pct_pos("market_return_63d"),
                "indexes_positive_126d_pct": _calc_pct_pos("market_return_126d"),
                "indexes_above_ema50_pct": _calc_pct_above_ema("price_vs_ema50"),
                "indexes_above_ema200_pct": _calc_pct_above_ema("price_vs_ema200"),
                "valid_indexes_count": int(valid_idx_cnt),
                "total_indexes_count": int(total_universe_size),
                "calculation_version": calculation_version,
            }
            breadth_records.append(rec)

        if not breadth_records:
            return pd.DataFrame()

        res_df = pd.DataFrame(breadth_records)
        res_df = res_df.sort_values("feature_datetime").reset_index(drop=True)

        # Clean infs and round breadth features to 6 decimals
        breadth_cols = [
            "indexes_positive_1d_pct", "indexes_positive_5d_pct", "indexes_positive_21d_pct",
            "indexes_positive_63d_pct", "indexes_positive_126d_pct",
            "indexes_above_ema50_pct", "indexes_above_ema200_pct"
        ]
        for col in breadth_cols:
            res_df[col] = res_df[col].round(6)

        return res_df
