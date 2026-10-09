"""
Risk & Reward Agent - Quantitative Risk Engine

Calculates deterministic, mathematically audited risk metrics using pure NumPy/Pandas:
- Volatility (20D, 60D, 252D annualized)
- Systematic Beta vs NIFTY 50 and Sector Benchmark
- Downside Deviation & Semi-Variance
- Maximum Drawdown & Current Drawdown
- Historical Value at Risk (VaR 95%, VaR 99%, 1D & 5D)
- Historical Conditional Value at Risk (CVaR / Expected Shortfall 95%, 99%)
- Liquidity proxy & Multi-factor risk decomposition
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
import numpy as np
import pandas as pd

from backend.agents.risk_reward.schema import (
    HistoricalRiskMetrics,
    RiskProfileBreakdown,
)

logger = logging.getLogger(__name__)


class RiskEngine:
    """Deterministic quantitative risk analytics engine."""

    def __init__(self, trading_days_per_year: int = 252):
        self.annualization_factor = np.sqrt(trading_days_per_year)
        self.trading_days = trading_days_per_year

    def compute_historical_risk(
        self,
        df_prices: pd.DataFrame,
        df_benchmark: Optional[pd.DataFrame] = None,
        df_sector: Optional[pd.DataFrame] = None,
        risk_free_rate_pct: float = 7.14,
    ) -> HistoricalRiskMetrics:
        """
        Computes historical volatility, beta, downside deviation, VaR, CVaR,
        and drawdowns from adjusted price series.
        """
        if df_prices.empty or len(df_prices) < 20:
            raise ValueError("Insufficient price history (minimum 20 trading sessions required).")

        # 1. Clean & Sort Dates
        df_p = df_prices.copy()
        df_p["candle_datetime"] = pd.to_datetime(df_p["candle_datetime"])
        df_p = df_p.sort_values("candle_datetime").reset_index(drop=True)
        closes = df_p["close_price"].astype(float).values
        volumes = df_p["volume"].astype(float).values if "volume" in df_p.columns else np.zeros(len(closes))

        # Arithmetic daily returns
        returns = np.diff(closes) / closes[:-1]
        dates = df_p["candle_datetime"].iloc[1:].values

        # 2. Volatilities (Annualized %)
        vol_20d = float(np.std(returns[-20:], ddof=1) * self.annualization_factor * 100) if len(returns) >= 20 else 0.0
        vol_60d = float(np.std(returns[-60:], ddof=1) * self.annualization_factor * 100) if len(returns) >= 60 else vol_20d
        vol_252d = float(np.std(returns[-252:], ddof=1) * self.annualization_factor * 100) if len(returns) >= 252 else vol_60d

        # 3. Systematic Risk (Beta vs NIFTY 50 and Sector)
        beta_nifty = 1.00
        corr_nifty = 0.70
        downside_beta = 1.00
        if df_benchmark is not None and not df_benchmark.empty:
            beta_nifty, corr_nifty = self._calculate_beta_and_correlation(df_p, df_benchmark)
            downside_beta = self._calculate_downside_beta(df_p, df_benchmark)
        else:
            downside_beta = beta_nifty

        beta_stability = round(float(downside_beta / max(abs(beta_nifty), 0.1)), 2)

        beta_sec = None
        if df_sector is not None and not df_sector.empty:
            beta_sec, _ = self._calculate_beta_and_correlation(df_p, df_sector)

        # 4. Downside Deviation relative to Daily Risk-Free Rate
        rf_daily = (risk_free_rate_pct / 100.0) / self.trading_days
        downside_diffs = np.minimum(0.0, returns - rf_daily)
        downside_dev = float(np.sqrt(np.mean(downside_diffs ** 2)) * self.annualization_factor * 100)

        # 5. Drawdown Analysis
        cum_max = np.maximum.accumulate(closes)
        drawdowns_pct = (closes - cum_max) / cum_max * 100.0
        max_dd = float(abs(np.min(drawdowns_pct)))
        curr_dd = float(abs(drawdowns_pct[-1]))

        # 6. Value at Risk (VaR) & Expected Shortfall (CVaR)
        # Historical simulation approach
        var_95_1d = float(abs(np.percentile(returns, 5.0) * 100))
        var_99_1d = float(abs(np.percentile(returns, 1.0) * 100))
        var_95_5d = round(var_95_1d * np.sqrt(5), 2)

        tail_5 = returns[returns <= np.percentile(returns, 5.0)]
        cvar_95_1d = float(abs(np.mean(tail_5) * 100)) if len(tail_5) > 0 else var_95_1d

        tail_1 = returns[returns <= np.percentile(returns, 1.0)]
        cvar_99_1d = float(abs(np.mean(tail_1) * 100)) if len(tail_1) > 0 else var_99_1d

        # 7. Liquidity Proxy
        avg_vol = float(np.mean(volumes[-20:])) if len(volumes) >= 20 else float(np.mean(volumes))
        if avg_vol > 500_000:
            liq_tier = "High"
        elif avg_vol > 50_000:
            liq_tier = "Moderate"
        else:
            liq_tier = "Low"

        return HistoricalRiskMetrics(
            volatility_20d=round(vol_20d, 2),
            volatility_60d=round(vol_60d, 2),
            volatility_252d=round(vol_252d, 2),
            beta_nifty50=round(beta_nifty, 2),
            beta_sector=round(beta_sec, 2) if beta_sec is not None else None,
            correlation_nifty50=round(corr_nifty, 2),
            downside_beta=round(downside_beta, 2),
            beta_stability_ratio=beta_stability,
            downside_deviation=round(downside_dev, 2),
            max_drawdown=round(max_dd, 2),
            current_drawdown=round(curr_dd, 2),
            var_95_1d=round(var_95_1d, 2),
            var_99_1d=round(var_99_1d, 2),
            var_95_5d=round(var_95_5d, 2),
            cvar_95_1d=round(cvar_95_1d, 2),
            cvar_99_1d=round(cvar_99_1d, 2),
            average_daily_volume=round(avg_vol, 0),
            liquidity_proxy_tier=liq_tier,
        )

    def _calculate_beta_and_correlation(
        self, df_stock: pd.DataFrame, df_bench: pd.DataFrame
    ) -> Tuple[float, float]:
        """Aligns daily returns by date and computes beta and correlation."""
        try:
            s_df = df_stock[["candle_datetime", "close_price"]].copy()
            s_df["date"] = pd.to_datetime(s_df["candle_datetime"]).dt.date
            s_df = s_df.drop_duplicates("date").sort_values("date")
            s_df["s_ret"] = s_df["close_price"].astype(float).pct_change()

            b_df = df_bench[["candle_datetime", "close_price"]].copy()
            b_df["date"] = pd.to_datetime(b_df["candle_datetime"]).dt.date
            b_df = b_df.drop_duplicates("date").sort_values("date")
            b_df["b_ret"] = b_df["close_price"].astype(float).pct_change()

            merged = pd.merge(s_df[["date", "s_ret"]], b_df[["date", "b_ret"]], on="date").dropna()
            if len(merged) < 20:
                return 1.0, 0.70

            # Window: last 252 days
            tail = merged.tail(252)
            s_arr = tail["s_ret"].values.astype(float)
            b_arr = tail["b_ret"].values.astype(float)
            cov_mat = np.cov(s_arr, b_arr)
            cov = cov_mat[0, 1]
            var_b = cov_mat[1, 1]

            beta = float(cov / var_b) if var_b > 1e-8 else 1.0
            corr = float(np.corrcoef(s_arr, b_arr)[0, 1])
            return beta, corr
        except Exception as e:
            logger.warning("Failed calculating empirical beta: %s. Using fallback 1.0.", e)
            return 1.0, 0.70

    def _calculate_downside_beta(
        self, df_stock: pd.DataFrame, df_bench: pd.DataFrame
    ) -> float:
        """
        Computes downside beta conditioned on negative benchmark return days:
        Downside Beta = Cov(R_s, R_b | R_b < 0) / Var(R_b | R_b < 0)
        """
        try:
            s_df = df_stock[["candle_datetime", "close_price"]].copy()
            s_df["date"] = pd.to_datetime(s_df["candle_datetime"]).dt.date
            s_df = s_df.drop_duplicates("date").sort_values("date")
            s_df["s_ret"] = s_df["close_price"].astype(float).pct_change()

            b_df = df_bench[["candle_datetime", "close_price"]].copy()
            b_df["date"] = pd.to_datetime(b_df["candle_datetime"]).dt.date
            b_df = b_df.drop_duplicates("date").sort_values("date")
            b_df["b_ret"] = b_df["close_price"].astype(float).pct_change()

            merged = pd.merge(s_df[["date", "s_ret"]], b_df[["date", "b_ret"]], on="date").dropna()
            tail = merged.tail(252)
            downside_tail = tail[tail["b_ret"] < 0]
            if len(downside_tail) >= 10:
                s_down = downside_tail["s_ret"].values.astype(float)
                b_down = downside_tail["b_ret"].values.astype(float)
                cov_mat = np.cov(s_down, b_down)
                cov = cov_mat[0, 1]
                var_b = cov_mat[1, 1]
                if var_b > 1e-8:
                    return float(cov / var_b)
            return 1.0
        except Exception as e:
            logger.warning("Failed calculating downside beta: %s. Using fallback 1.0.", e)
            return 1.0

    def evaluate_risk_profile(
        self,
        historical_metrics: HistoricalRiskMetrics,
        fundamental_evidence: Optional[Dict[str, Any]] = None,
        technical_evidence: Optional[Dict[str, Any]] = None,
        news_evidence: Optional[Dict[str, Any]] = None,
        market_evidence: Optional[Dict[str, Any]] = None,
    ) -> RiskProfileBreakdown:
        """
        Decomposes total security risk into specific sub-factor scores (0 to 100),
        integrating empirical metrics with specialist agent evidence without double counting.
        """
        # 1. Systematic Risk Score (derived from Beta: 1.0 Beta ~ 50/100, 1.5 Beta ~ 75/100)
        beta_score = float(np.clip(historical_metrics.beta_nifty50 * 50.0, 10.0, 100.0))

        # 2. Volatility Risk Score (derived from 252D volatility: 15% vol ~ 35, 30% vol ~ 70)
        vol_score = float(np.clip(historical_metrics.volatility_252d * 2.33, 10.0, 100.0))

        # 3. Downside & Tail Risk Score (derived from CVaR 95%: 2.5% loss ~ 40, 5.0% loss ~ 80)
        downside_score = float(np.clip(historical_metrics.cvar_95_1d * 16.0, 15.0, 100.0))

        # 4. Drawdown Risk Score (derived from Max Drawdown)
        dd_score = float(np.clip(historical_metrics.max_drawdown * 1.5, 10.0, 100.0))

        # 5. Liquidity Risk Score
        liq_score = 20.0 if historical_metrics.liquidity_proxy_tier == "High" else 50.0 if historical_metrics.liquidity_proxy_tier == "Moderate" else 85.0

        # 6. Fundamental Risk Score (derived from Solvency and Financial Health)
        fund_score = 45.0  # Default neutral
        if fundamental_evidence:
            scorecard = fundamental_evidence.get("scorecard", {})
            solvency_score = scorecard.get("solvency_score", 70.0)
            overall_health = scorecard.get("overall_fundamental_score", 70.0)
            # Invert: higher health score -> lower risk score
            fund_score = float(np.clip(100.0 - (solvency_score * 0.6 + overall_health * 0.4), 10.0, 95.0))

        # 7. Technical Risk Score (derived from Trend breakdown, RSI extremity, and Kronos uncertainty)
        tech_score = 45.0
        if technical_evidence:
            tech_state = technical_evidence.get("technical_state", {})
            trend = tech_state.get("trend_state", "Consolidation")
            kronos = technical_evidence.get("kronos_forecast", {})
            uncertainty = kronos.get("uncertainty_score", 0.50)

            t_base = 30.0 if "Uptrend" in trend else 50.0 if "Consolidation" in trend else 80.0
            tech_score = float(np.clip(t_base + uncertainty * 20.0, 15.0, 95.0))

        # 8. Event/News Risk Score
        event_score = 35.0
        if news_evidence:
            net_impact = news_evidence.get("net_financial_impact_score", 0.0)
            # Negative news increases event risk
            if net_impact < -20.0:
                event_score = float(np.clip(50.0 + abs(net_impact) * 0.5, 50.0, 95.0))
            elif net_impact > 20.0:
                event_score = float(np.clip(35.0 - net_impact * 0.2, 15.0, 50.0))

        # 9. Market/Regime Risk Score
        market_score = 40.0
        if market_evidence:
            regime = market_evidence.get("market_regime", {})
            vol_regime_score = regime.get("volatility_score", 70.0)  # 100 = calm, 0 = panic
            market_score = float(np.clip(100.0 - vol_regime_score, 15.0, 95.0))

        # 10. Composite Weighted Risk Score
        # Weights: Fundamental (20%), Systematic (15%), Volatility (15%), Downside (15%), Drawdown (10%), Technical (10%), Event (10%), Liquidity (5%)
        composite = (
            fund_score * 0.20
            + beta_score * 0.15
            + vol_score * 0.15
            + downside_score * 0.15
            + dd_score * 0.10
            + tech_score * 0.10
            + event_score * 0.10
            + liq_score * 0.05
        )
        composite = round(float(np.clip(composite, 5.0, 98.0)), 1)

        # Risk Tier Classification
        if composite < 30.0:
            tier = "Low Risk"
        elif composite < 50.0:
            tier = "Moderate Risk"
        elif composite < 70.0:
            tier = "Elevated Risk"
        elif composite < 85.0:
            tier = "High Risk"
        else:
            tier = "Extreme Risk"

        return RiskProfileBreakdown(
            overall_risk_score=composite,
            risk_tier=tier,
            market_risk_score=round(market_score, 1),
            systematic_risk_score=round(beta_score, 1),
            volatility_risk_score=round(vol_score, 1),
            downside_risk_score=round(downside_score, 1),
            drawdown_risk_score=round(dd_score, 1),
            liquidity_risk_score=round(liq_score, 1),
            fundamental_risk_score=round(fund_score, 1),
            technical_risk_score=round(tech_score, 1),
            event_risk_score=round(event_score, 1),
            weighting_method="EVIDENCE_WEIGHTED_HEURISTIC",
        )
