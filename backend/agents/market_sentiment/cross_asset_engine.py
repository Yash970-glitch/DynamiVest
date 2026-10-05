"""
Cross-Asset Spillover Engine - Multi-Asset Transmission Dynamics

Examines directional transmission channels between:
- Macro Drivers (Crude Oil, USD/INR, Copper, Gold, Silver)
- Indian Targets (NIF50, NIFIT, NIFAUT, NIFFMC, NIFMET, NIFENE, NIFBAN, NIFPHA, NIFINF)

Calculates:
- Multi-horizon rolling return correlations (20D, 60D, 120D, 252D)
- Relationship status (Strengthening, Weakening, Decoupled, Stable)
- Strict causal lead-lag analysis (Driver lagged by 1D, 3D, 5D, 10D, 20D - zero future lookahead)
- Directional transmission roles (Shock Transmitter vs Shock Receiver)
"""

from typing import List, Dict, Tuple, Optional
import numpy as np
import pandas as pd
from backend.agents.market_sentiment.schema import CrossAssetSpillover


class CrossAssetEngine:
    """Evaluates cross-asset correlations, directional lead-lags, and transmission channels."""

    # Monitored Transmission Channels with explicit economic rationale
    KEY_CHANNELS = [
        # 1. Crude Oil Channels
        {
            "pair": "CRUDEOIL -> NIFAUT",
            "driver": "CRUDEOIL",
            "target": "NIFAUT",
            "thesis": "Crude oil spikes increase vehicle operating and fuel costs, historically compressing automaker gross margins.",
        },
        {
            "pair": "CRUDEOIL -> NIFFMC",
            "driver": "CRUDEOIL",
            "target": "NIFFMC",
            "thesis": "Petroleum derivatives drive packaging and transport inflation, creating margin headwinds for consumer staples.",
        },
        {
            "pair": "CRUDEOIL -> NIFENE",
            "driver": "CRUDEOIL",
            "target": "NIFENE",
            "thesis": "Higher crude realizations support upstream oil extractors and gross refining margins for domestic energy majors.",
        },
        {
            "pair": "CRUDEOIL -> NIF50",
            "driver": "CRUDEOIL",
            "target": "NIF50",
            "thesis": "India imports >85% of crude requirements; persistent oil surges act as a macro tax on corporate India and current account deficit.",
        },
        # 2. USD/INR Channels
        {
            "pair": "USDINR -> NIFIT",
            "driver": "USDINR",
            "target": "NIFIT",
            "thesis": "Rupee depreciation enhances rupee realizations on dollar-billed contracts for Indian IT services exporters.",
        },
        {
            "pair": "USDINR -> NIFPHA",
            "driver": "USDINR",
            "target": "NIFPHA",
            "thesis": "Indian pharma exporters generate significant revenue in US dollars, benefiting from dollar strength.",
        },
        {
            "pair": "USDINR -> NIF50",
            "driver": "USDINR",
            "target": "NIF50",
            "thesis": "Rapid rupee depreciation historically reflects FII capital outflows and macro vulnerability.",
        },
        {
            "pair": "USDINR -> NIFBAN",
            "driver": "USDINR",
            "target": "NIFBAN",
            "thesis": "Currency stress limits monetary easing room for RBI and elevates systemic imported inflation risks for lenders.",
        },
        # 3. Industrial & Precious Metals Channels
        {
            "pair": "COPPER -> NIFMET",
            "driver": "COPPER",
            "target": "NIFMET",
            "thesis": "Doctor Copper serves as a global manufacturing bellwether, driving domestic metal producers' pricing power.",
        },
        {
            "pair": "COPPER -> NIFINF",
            "driver": "COPPER",
            "target": "NIFINF",
            "thesis": "Surging industrial metal prices raise capex input costs for infrastructure and capital goods construction.",
        },
        {
            "pair": "GOLD -> NIF50",
            "driver": "GOLD",
            "target": "NIF50",
            "thesis": "Gold acts as a counter-cyclical safe-haven asset, reflecting systemic liquidity and global risk aversion.",
        },
        {
            "pair": "SILVER -> GOLD",
            "driver": "SILVER",
            "target": "GOLD",
            "thesis": "Silver-to-Gold ratio captures industrial demand and speculative risk appetite vs sovereign safe-haven demand.",
        },
    ]

    def __init__(self):
        pass

    def evaluate_spillovers(
        self,
        prices_df: pd.DataFrame,
        as_of_date: Optional[pd.Timestamp] = None,
    ) -> List[CrossAssetSpillover]:
        """
        Calculates cross-asset spillover dynamics across defined asset pairs.
        """
        df = prices_df.copy()
        if as_of_date is not None:
            df = df.loc[df.index <= as_of_date]

        # Calculate daily returns cleanly without deprecated pandas arguments
        df_clean = df.ffill()
        returns_df = df_clean.pct_change().dropna(how="all")

        spillovers: List[CrossAssetSpillover] = []

        for ch in self.KEY_CHANNELS:
            pair_name = ch["pair"]
            driver = ch["driver"]
            target = ch["target"]
            thesis = ch["thesis"]

            if driver not in returns_df.columns or target not in returns_df.columns:
                continue

            pair_ret = returns_df[[driver, target]].dropna()
            if len(pair_ret) < 30:
                continue

            # Calculate rolling Pearson correlations across 20D, 60D, 120D, 252D
            c20 = self._safe_corr(pair_ret[driver].tail(20), pair_ret[target].tail(20))
            c60 = self._safe_corr(pair_ret[driver].tail(60), pair_ret[target].tail(60))
            c120 = self._safe_corr(pair_ret[driver].tail(120), pair_ret[target].tail(120))
            c252 = self._safe_corr(pair_ret[driver].tail(252), pair_ret[target].tail(252))

            # Classify correlation trajectory and strength
            status = self._classify_correlation_status(c20, c60, c252)
            strength = self._classify_strength(c20)
            is_significant = self._is_statistically_significant(c20, n=20)
            is_reversal = self._is_relationship_reversal(c20, c252)

            # Strict Driver-Lagged Analysis (Driver at t-k vs Target at t)
            # Lags: 1D, 3D, 5D, 10D, 20D - completely eliminating future lookahead bias
            best_lag, max_lead_corr = self._calculate_driver_lead_lag(pair_ret[driver], pair_ret[target])

            lead_summary = f"{driver} leads {target} by {best_lag} trading days (lead corr: {max_lead_corr:+.2f})"

            # Transmission role
            transmission_role = "Shock Transmitter" if abs(c20) > 0.25 else "Neutral"

            spillovers.append(
                CrossAssetSpillover(
                    asset_pair=pair_name,
                    driver_asset=driver,
                    target_asset=target,
                    correlation_20d=round(c20, 2),
                    correlation_60d=round(c60, 2),
                    correlation_120d=round(c120, 2),
                    correlation_252d=round(c252, 2),
                    correlation_status=status,
                    relationship_strength=strength,
                    is_statistically_significant=is_significant,
                    is_relationship_reversal=is_reversal,
                    optimal_lag_days=int(best_lag),
                    lead_lag_summary=lead_summary,
                    transmission_role=transmission_role,
                    economic_rationale=thesis,
                )
            )

        return spillovers

    def evaluate_system_connectedness(
        self,
        prices_df: pd.DataFrame,
    ) -> Tuple[float, List[str], List[str]]:
        """
        Computes simplified Diebold-Yilmaz Covariance Spillover Index across core macro-equity assets.
        Returns:
            - system_connectedness_pct (0.0 to 100.0%)
            - net_shock_transmitters (List of symbols transmitting more variance than receiving)
            - net_shock_receivers (List of symbols receiving more variance than transmitting)
        """
        core_assets = ["CRUDEOIL", "USDINR", "GOLD", "COPPER", "NIF50", "NIFAUT", "NIFIT", "NIFMET", "NIFENE", "NIFBAN"]
        available = [a for a in core_assets if a in prices_df.columns]
        if len(available) < 4:
            return 0.0, [], []

        df_sub = prices_df[available].ffill().pct_change().tail(60).dropna()
        if len(df_sub) < 20:
            return 0.0, [], []

        # Standardized correlation matrix
        corr_matrix = df_sub.corr().values
        n = len(available)

        # Off-diagonal absolute correlation / variance spillover ratio
        total_system_variance = np.sum(np.abs(corr_matrix))
        off_diag_variance = total_system_variance - np.trace(np.abs(corr_matrix))
        system_connectedness = float((off_diag_variance / max(1.0, total_system_variance)) * 100.0)

        # Outward vs Inward spillover per asset
        outward = np.sum(np.abs(corr_matrix), axis=1) - np.diag(np.abs(corr_matrix))
        inward = np.sum(np.abs(corr_matrix), axis=0) - np.diag(np.abs(corr_matrix))
        net_spillover = outward - inward

        transmitters = []
        receivers = []
        for i, sym in enumerate(available):
            if net_spillover[i] > 0.15:
                transmitters.append(sym)
            elif net_spillover[i] < -0.15:
                receivers.append(sym)

        return round(system_connectedness, 1), transmitters, receivers

    def _classify_strength(self, corr: float) -> str:
        """Classifies economic and statistical strength of correlation magnitude."""
        c = abs(corr)
        if c < 0.15:
            return "Negligible"
        elif c < 0.35:
            return "Weak"
        elif c < 0.60:
            return "Moderate"
        elif c < 0.80:
            return "Strong"
        else:
            return "Very Strong"

    def _is_statistically_significant(self, corr: float, n: int = 20) -> bool:
        """Checks if correlation is statistically significant at p < 0.05 (|t| >= 2.10)."""
        c = abs(corr)
        if c >= 0.999:
            return True
        t_stat = c * np.sqrt((n - 2) / max(0.001, 1 - c**2))
        return bool(t_stat >= 2.10)

    def _is_relationship_reversal(self, c20: float, c252: float) -> bool:
        """Flags if 20-day relationship inverted in sign vs annual baseline."""
        return bool((c20 * c252 < 0) and abs(c20) >= 0.25 and abs(c252) >= 0.20)

    def _safe_corr(self, s1: pd.Series, s2: pd.Series) -> float:
        """Computes Pearson correlation safely without NaN/DivZero errors."""
        if len(s1) < 5 or s1.std() == 0 or s2.std() == 0:
            return 0.0
        corr = s1.corr(s2)
        return 0.0 if np.isnan(corr) else float(corr)

    def _classify_correlation_status(self, c20: float, c60: float, c252: float) -> str:
        """Classifies correlation trajectory with clear financial naming."""
        if abs(c20) < 0.15 and abs(c252) > 0.35:
            return "Decoupled"
        diff_from_long = c20 - c252
        if c20 > 0:
            if diff_from_long > 0.20:
                return "Strengthening Positive"
            elif diff_from_long < -0.20:
                return "Weakening Positive"
            else:
                return "Stable Positive"
        else:
            if diff_from_long < -0.20:
                return "Strengthening Negative"
            elif diff_from_long > 0.20:
                return "Weakening Negative"
            else:
                return "Stable Negative"

    def _calculate_driver_lead_lag(self, driver_ret: pd.Series, target_ret: pd.Series) -> Tuple[int, float]:
        """
        Calculates optimal lead lag where DRIVER STRICTLY LEADS TARGET.
        Lags tested: 1D, 3D, 5D, 10D, 20D. Zero target-leads-driver lookahead.
        """
        lags = [1, 3, 5, 10, 20]
        best_lag = 1
        best_abs_corr = -1.0
        best_corr = 0.0

        for lag in lags:
            # Driver lagged by 'lag' days: driver_ret[t - lag] vs target_ret[t]
            d_lagged = driver_ret.iloc[:-lag]
            t_curr = target_ret.iloc[lag:]
            corr = self._safe_corr(d_lagged, t_curr)
            if abs(corr) > best_abs_corr:
                best_abs_corr = abs(corr)
                best_lag = lag
                best_corr = corr

        return best_lag, best_corr
