"""
Sequence-Based Pattern & Relationship Model

Evaluates temporal sequences of technical features and OHLCV market behavior:
- Builds multi-dimensional temporal feature representations (20-day sequence vectors).
- Computes empirical pattern similarity with historical market configurations.
- Calculates post-pattern forward return distributions (+5d, +20d, +60d).
- Produces probabilistic upward/downward likelihoods and expected returns.
"""

from typing import List, Optional, Tuple
import pandas as pd
import numpy as np

from backend.agents.technical.schema import (
    HistoricalPatternMatch,
    PatternRelationshipAnalysis,
)


class PatternRelationshipModel:
    """
    Temporal sequence pattern similarity and historical relationship model.
    """

    FEATURE_COLS = [
        "price_vs_ema20",
        "price_vs_ema50",
        "price_vs_ema200",
        "return_5d",
        "return_20d",
        "rsi_14",
        "macd_histogram",
        "atr_pct",
        "volatility_20d",
        "drawdown_252d",
        "volume_ratio_20d",
    ]

    @classmethod
    def analyze(
        cls,
        df_features: pd.DataFrame,
        df_prices: pd.DataFrame,
        sequence_len: int = 10,
        top_k: int = 15,
        min_history_buffer: int = 60,
    ) -> PatternRelationshipAnalysis:
        """
        Compare current technical sequence with past configurations and evaluate
        empirical forward returns.
        """
        if df_features.empty or len(df_features) < (sequence_len + min_history_buffer):
            return cls._empty_analysis()

        # Merge price closes with features to compute forward returns
        df = df_features.copy()
        if "close_price" not in df.columns:
            # Align closes to feature rows by date, not by row position
            if "close_price" in df_prices.columns and "feature_datetime" in df.columns:
                px = df_prices[["candle_datetime", "close_price"]].copy()
                px["_d"] = pd.to_datetime(px["candle_datetime"]).dt.date
                df["_d"] = pd.to_datetime(df["feature_datetime"]).dt.date
                df = df.merge(px[["_d", "close_price"]].drop_duplicates("_d"), on="_d", how="inner")
            else:
                return cls._empty_analysis()
            if len(df) < (sequence_len + min_history_buffer):
                return cls._empty_analysis()

        # Calculate forward returns
        closes = df["close_price"].astype(float).values
        n = len(df)

        # Standardize available features for vector similarity
        available_cols = [c for c in cls.FEATURE_COLS if c in df.columns]
        if not available_cols:
            return cls._empty_analysis()

        feat_matrix = df[available_cols].fillna(0.0).astype(float).values
        # Z-score normalization across the asset's history
        mean = np.mean(feat_matrix, axis=0)
        std = np.std(feat_matrix, axis=0)
        std[std == 0] = 1.0
        norm_matrix = (feat_matrix - mean) / std

        current_vector = norm_matrix[-sequence_len:].flatten()
        norm_current = np.linalg.norm(current_vector)
        if norm_current == 0:
            norm_current = 1.0

        matches: List[Tuple[float, int, str]] = []

        # Scan historical windows (leaving room for forward returns + gap to avoid self-match)
        search_limit = n - sequence_len - min_history_buffer
        for i in range(sequence_len, search_limit):
            hist_vector = norm_matrix[i - sequence_len : i].flatten()
            norm_hist = np.linalg.norm(hist_vector)
            if norm_hist == 0:
                continue

            # Cosine similarity
            sim = float(np.dot(current_vector, hist_vector) / (norm_current * norm_hist))
            if sim > 0.30:  # meaningful correlation
                date_str = str(df.iloc[i].get("feature_datetime", df.iloc[i].get("period_end_date", f"Step-{i}")))[:10]
                matches.append((sim, i, date_str))

        if not matches:
            # Fallback if no strong match found: take top 5 closest
            for i in range(sequence_len, search_limit):
                hist_vector = norm_matrix[i - sequence_len : i].flatten()
                sim = float(np.dot(current_vector, hist_vector) / (norm_current * (np.linalg.norm(hist_vector) or 1.0)))
                date_str = str(df.iloc[i].get("feature_datetime", f"Step-{i}"))[:10]
                matches.append((sim, i, date_str))

        # Keep only non-overlapping episodes: adjacent days are near-copies of the
        # same setup and would make a handful of episodes look like many.
        matches.sort(key=lambda x: x[0], reverse=True)
        selected_matches = []
        for m in matches:
            if all(abs(m[1] - s_[1]) > max(sequence_len, 20) for s_ in selected_matches):
                selected_matches.append(m)
            if len(selected_matches) >= top_k:
                break

        # Extract forward returns from matched historical points
        match_objects: List[HistoricalPatternMatch] = []
        forward_20d_returns: List[float] = []

        for sim, idx, dt_str in selected_matches:
            c_base = closes[idx]
            ret_5d = (closes[min(n - 1, idx + 5)] - c_base) / c_base if (idx + 5 < n and c_base > 0) else 0.0
            ret_20d = (closes[min(n - 1, idx + 20)] - c_base) / c_base if (idx + 20 < n and c_base > 0) else 0.0
            ret_60d = (closes[min(n - 1, idx + 60)] - c_base) / c_base if (idx + 60 < n and c_base > 0) else 0.0

            forward_20d_returns.append(ret_20d)
            match_objects.append(
                HistoricalPatternMatch(
                    historical_date=dt_str,
                    similarity_score=round(max(0.0, min(1.0, (sim + 1.0) / 2.0)), 3),
                    subsequent_5d_return=round(ret_5d, 4),
                    subsequent_20d_return=round(ret_20d, 4),
                    subsequent_60d_return=round(ret_60d, 4),
                )
            )

        # Compute empirical forward return distribution
        returns_arr = np.array(forward_20d_returns)
        up_count = np.sum(returns_arr > 0)
        total_count = len(returns_arr)

        # Shrink toward the stock's own base rate of positive 20-day returns, with
        # the weight of 10 pseudo-episodes, so 3 matches cannot claim 100%.
        all_fwd = (closes[20:] - closes[:-20]) / np.where(closes[:-20] > 0, closes[:-20], np.nan)
        base_rate = float(np.nanmean(all_fwd > 0)) if len(all_fwd) else 0.5
        prior_n = 10.0
        prob_up = float((up_count + prior_n * base_rate) / (total_count + prior_n))
        prob_down = 1.0 - prob_up
        expected_ret = float(np.mean(returns_arr)) if total_count > 0 else 0.0
        median_ret = float(np.median(returns_arr)) if total_count > 0 else 0.0
        std_ret = float(np.std(returns_arr)) if total_count > 0 else 0.0

        avg_similarity = float(np.mean([m.similarity_score for m in match_objects])) if match_objects else 0.50
        confidence = float(min(1.0, avg_similarity * (total_count / (total_count + prior_n))))

        # Detect configuration narrative
        latest = df_features.iloc[-1]
        p_ema50 = latest.get("price_vs_ema50") or 0.0
        rsi = latest.get("rsi_14") or 50.0

        if p_ema50 > 0 and rsi > 55:
            config_desc = "Bullish Momentum Continuation Configuration"
        elif p_ema50 < 0 and rsi < 45:
            config_desc = "Bearish Trend Persistence Configuration"
        elif p_ema50 > 0 and rsi <= 45:
            config_desc = "Mean-Reverting Pullback in Uptrend"
        elif p_ema50 < 0 and rsi >= 55:
            config_desc = "Counter-Trend Relief Rally in Downtrend"
        else:
            config_desc = "Symmetrical Consolidation & Rangebound Compression"

        return PatternRelationshipAnalysis(
            detected_configuration=config_desc,
            probability_upward_20d=round(prob_up, 3),
            probability_downward_20d=round(prob_down, 3),
            expected_return_20d=round(expected_ret, 4),
            median_return_20d=round(median_ret, 4),
            return_standard_deviation_20d=round(std_ret, 4),
            historical_match_count=total_count,
            top_historical_matches=match_objects[:5],
            confidence=round(confidence, 3),
        )

    @classmethod
    def _empty_analysis(cls) -> PatternRelationshipAnalysis:
        return PatternRelationshipAnalysis(
            detected_configuration="Insufficient Sequence History",
            probability_upward_20d=0.50,
            probability_downward_20d=0.50,
            expected_return_20d=0.0,
            median_return_20d=0.0,
            return_standard_deviation_20d=0.0,
            historical_match_count=0,
            top_historical_matches=[],
            confidence=0.0,
        )
