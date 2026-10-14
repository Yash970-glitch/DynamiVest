"""
Risk & Reward Agent - Expected Return, Hurdle & Alpha Engine

Calculates:
1. CAPM Required Return Hurdle Rate (using official RBI G-Sec yield)
2. Incremental Evidence-Backed Risk Premia
3. Multi-Horizon Expected Returns (Short-term 20D, Medium-term 60D, Long-term 12M)
4. Ex-Ante Alpha (Expected Return - Required Return)
5. Risk-Adjusted Efficiency Ratios (Sharpe, Sortino, Treynor, Calmar)
"""

import logging
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd

from backend.agents.risk_reward.schema import (
    RequiredReturnHurdle,
    ExpectedReturnHorizon,
    ExpectedReturnContribution,
    MultiHorizonExpectedReturn,
    AlphaAssessment,
    RiskAdjustedMetrics,
    HistoricalRiskMetrics,
    RiskProfileBreakdown,
)

logger = logging.getLogger(__name__)


class ReturnEngine:
    """Quantitative hurdle, expected return, and alpha engine."""

    def __init__(self, default_erp: float = 5.50):
        self.equity_risk_premium = default_erp  # Standard Indian market equity risk premium (%)

    def compute_required_hurdle(
        self,
        risk_free_rate_pct: float,
        beta: float,
        risk_profile: RiskProfileBreakdown,
    ) -> RequiredReturnHurdle:
        """
        Calculates CAPM required hurdle rate and evidence-backed incremental premia:
        R_capm = Rf + Beta * ERP
        """
        capm_hurdle = risk_free_rate_pct + (beta * self.equity_risk_premium)

        # Incremental evidence-backed risk premia (strictly justified, no arbitrary inflation)
        premia: List[Dict[str, Any]] = []
        incremental_total = 0.0

        if risk_profile.liquidity_risk_score > 70.0:
            p = 0.50
            incremental_total += p
            premia.append({
                "premium_name": "Illiquidity Risk Premium",
                "magnitude_pct": p,
                "evidence": f"Low trading volume concentration (score: {risk_profile.liquidity_risk_score}/100)",
            })

        if risk_profile.fundamental_risk_score > 70.0:
            p = 0.75
            incremental_total += p
            premia.append({
                "premium_name": "Solvency & Leverage Risk Premium",
                "magnitude_pct": p,
                "evidence": f"Elevated balance sheet gearing or margin friction (score: {risk_profile.fundamental_risk_score}/100)",
            })

        if risk_profile.event_risk_score > 70.0:
            p = 0.50
            incremental_total += p
            premia.append({
                "premium_name": "Event Shock Risk Premium",
                "magnitude_pct": p,
                "evidence": f"Persistent negative catalyst exposure (score: {risk_profile.event_risk_score}/100)",
            })

        adjusted_hurdle = round(capm_hurdle + incremental_total, 2)

        erp_metadata = {
            "equity_risk_premium": round(self.equity_risk_premium, 2),
            "source": "NSE NIFTY 50 Long-Term Excess Spread over 10Y G-Sec & Damodaran India ERP",
            "methodology": "Trailing Geometric Market Excess Spread over 10Y Benchmark G-Sec Yield",
            "as_of": "2026",
            "version": "v1.0",
        }

        return RequiredReturnHurdle(
            risk_free_rate=round(risk_free_rate_pct, 2),
            market_equity_risk_premium=round(self.equity_risk_premium, 2),
            beta=round(beta, 2),
            capm_hurdle_rate=round(capm_hurdle, 2),
            adjusted_hurdle_rate=adjusted_hurdle,
            risk_premia_breakdown=premia,
            erp_metadata=erp_metadata,
        )

    # Sanity bounds only. These are wide on purpose: a stock can be expected to lose money.
    LT_RETURN_BOUNDS = (-40.0, 60.0)

    @staticmethod
    def extract_roe(fundamental_evidence: Optional[Dict[str, Any]]) -> Optional[float]:
        """ROE as a decimal from fundamental evidence, or None when unavailable."""
        if not fundamental_evidence:
            return None
        dupont = fundamental_evidence.get("dupont_analysis") or {}
        for key in ("calculated_roe", "roe_latest"):
            val = dupont.get(key)
            if val is not None:
                try:
                    return float(val)
                except (TypeError, ValueError):
                    continue
        return None

    @staticmethod
    def fundamental_anchor_contribution(
        roe: Optional[float],
        health_score: Optional[float],
        risk_free_rate_pct: float,
    ) -> float:
        """
        Heuristic excess return attributable to return on equity and balance-sheet
        health: 0.35 x (ROE - Rf) + 0.08 x (health - 50), clipped to [-6, +10]%.
        Missing inputs contribute zero rather than a favourable default.
        """
        contrib = 0.0
        if roe is not None:
            contrib += ((roe * 100.0) - risk_free_rate_pct) * 0.35
        if health_score is not None:
            contrib += (health_score - 50.0) * 0.08
        return round(float(np.clip(contrib, -6.0, 10.0)), 2)

    @classmethod
    def comparable_long_term_return(
        cls,
        roe: Optional[float],
        health_score: Optional[float],
        risk_free_rate_pct: float,
        volatility_252d: float,
    ) -> float:
        """
        Long-term expected return built only from inputs available for every stock
        (Rf, ROE, health, volatility). Used to compare a stock with its peers on
        the same basis, so peer rankings are not artefacts of differing formulas.
        """
        risk_penalty = -0.50 if volatility_252d > 28.0 else 0.0
        er = risk_free_rate_pct + cls.fundamental_anchor_contribution(roe, health_score, risk_free_rate_pct) + risk_penalty
        return round(float(np.clip(er, *cls.LT_RETURN_BOUNDS)), 2)

    @staticmethod
    def market_regime_contribution(market_evidence: Optional[Dict[str, Any]]) -> float:
        """(market health - 50) / 25, clipped to [-2, +2]%. Zero when no market evidence."""
        if not market_evidence:
            return 0.0
        regime = market_evidence.get("market_regime") or {}
        health = regime.get("overall_market_health")
        if health is None:
            return 0.0
        return round(float(np.clip((float(health) - 50.0) / 25.0, -2.0, 2.0)), 2)

    def compute_multi_horizon_expected_return(
        self,
        technical_evidence: Optional[Dict[str, Any]],
        fundamental_evidence: Optional[Dict[str, Any]],
        news_evidence: Optional[Dict[str, Any]],
        market_evidence: Optional[Dict[str, Any]],
        historical_metrics: HistoricalRiskMetrics,
        risk_free_rate_pct: float = 6.92,
    ) -> MultiHorizonExpectedReturn:
        """
        Builds heuristic expected return estimates for three horizons. None of
        these are validated forecasts; each horizon carries its methodology.

        1. Short-term (20D): technical price forecast median + news adjustment.
        2. Medium-term (60D): blend of short-term drift and long-term estimate.
        3. Long-term (12M): Rf + fundamental anchor + technical + market + news - risk penalty.
        """
        # 1. Short-term
        st_ret = 0.0
        st_conf = 0.40
        st_lower = -5.0
        st_upper = +5.0
        st_anchor = "No technical forecast available"
        st_method = "No price forecast; zero expected drift assumed."
        news_adj = 0.0

        fc = (technical_evidence or {}).get("price_forecast")
        if fc:
            st_ret = float(fc.get("expected_forward_return_pct", 0.0))
            st_conf = float(1.0 - fc.get("uncertainty_score", 0.5))
            model = fc.get("model_version", "unknown")
            st_anchor = f"Technical price forecast ({model})"
            st_method = fc.get("methodology") or f"Median of {model} forecast paths."
            if fc.get("skill_assessment"):
                st_method += " " + fc["skill_assessment"]
            last_p = (technical_evidence.get("security_info") or {}).get("last_close_price") or fc.get("current_price") or 0.0
            if last_p:
                p_10th = fc.get("lower_bound_terminal_10th", last_p * 0.95)
                p_90th = fc.get("upper_bound_terminal_90th", last_p * 1.05)
                st_lower = round((p_10th - last_p) / last_p * 100.0, 2)
                st_upper = round((p_90th - last_p) / last_p * 100.0, 2)

        if news_evidence:
            net_impact = news_evidence.get("net_financial_impact_score", 0.0) or 0.0
            news_adj = round(float(net_impact) * 0.03, 2)
            st_ret += news_adj
            st_method += f" News adjustment {news_adj:+.2f}% (0.03 x net impact score, heuristic)."

        short_term = ExpectedReturnHorizon(
            horizon_label="SHORT_TERM",
            horizon_days=20,
            expected_return_pct=round(st_ret, 2),
            primary_anchor=st_anchor,
            confidence=round(float(np.clip(st_conf, 0.10, 0.95)), 2),
            uncertainty_range_lower=st_lower,
            uncertainty_range_upper=st_upper,
            methodology=st_method,
            is_heuristic=bool((fc or {}).get("is_heuristic", True)) or bool(news_evidence),
        )

        # 3. Long-term (computed before medium-term, which blends the two)
        baseline_rf = round(risk_free_rate_pct, 2)
        roe = self.extract_roe(fundamental_evidence)
        health_score = None
        lt_conf = 0.40
        lt_anchor = "Risk-free rate only (no fundamental evidence)"
        if fundamental_evidence:
            health_score = (fundamental_evidence.get("scorecard") or {}).get("overall_fundamental_score")
            lt_conf = round(float(np.clip((health_score or 50.0) / 100.0, 0.30, 0.80)), 2)
            lt_anchor = "Fundamental return on equity and balance-sheet health"
        fund_contrib = self.fundamental_anchor_contribution(roe, health_score, baseline_rf)

        tech_contrib = round(float(np.clip(st_ret * 0.35, -2.5, 4.0)), 2)
        market_contrib = self.market_regime_contribution(market_evidence)
        news_contrib = round(float(np.clip(news_adj * 1.5, -2.0, 2.0)), 2)
        risk_penalty = -0.50 if historical_metrics.volatility_252d > 28.0 else 0.0

        lt_raw = baseline_rf + fund_contrib + tech_contrib + market_contrib + news_contrib + risk_penalty
        lt_ret = round(float(np.clip(lt_raw, *self.LT_RETURN_BOUNDS)), 2)

        contributions = ExpectedReturnContribution(
            baseline_rf_rate=baseline_rf,
            fundamental_anchor_contribution=fund_contrib,
            technical_momentum_contribution=tech_contrib,
            market_regime_contribution=market_contrib,
            news_catalyst_contribution=news_contrib,
            risk_penalty_discount=risk_penalty,
            total_expected_return=lt_ret,
        )
        roe_txt = f"{roe * 100:.1f}%" if roe is not None else "n/a"
        long_term = ExpectedReturnHorizon(
            horizon_label="LONG_TERM",
            horizon_days=252,
            expected_return_pct=lt_ret,
            primary_anchor=lt_anchor,
            confidence=lt_conf,
            uncertainty_range_lower=round(lt_ret - historical_metrics.volatility_252d * 0.8, 2),
            uncertainty_range_upper=round(lt_ret + historical_metrics.volatility_252d * 0.8, 2),
            contributions=contributions,
            methodology=(
                f"Heuristic sum: Rf {baseline_rf:.2f}% + fundamental {fund_contrib:+.2f}% "
                f"(0.35 x (ROE {roe_txt} - Rf) + 0.08 x (health - 50)) + technical {tech_contrib:+.2f}% "
                f"(0.35 x short-term) + market {market_contrib:+.2f}% + news {news_contrib:+.2f}% "
                f"+ risk {risk_penalty:+.2f}%. Not validated out-of-sample."
            ),
        )

        # 2. Medium-term: half short-term drift extrapolated, half long-term pro-rated
        mt_ret = round(0.5 * (st_ret / 20.0 * 60.0) + 0.5 * (lt_ret / 252.0 * 60.0), 2)
        medium_term = ExpectedReturnHorizon(
            horizon_label="MEDIUM_TERM",
            horizon_days=60,
            expected_return_pct=mt_ret,
            primary_anchor="Blend of short-term forecast drift and long-term estimate",
            confidence=round(float(np.clip((short_term.confidence + lt_conf) / 2.0, 0.10, 0.90)), 2),
            uncertainty_range_lower=round(mt_ret - historical_metrics.volatility_60d * 0.5, 2),
            uncertainty_range_upper=round(mt_ret + historical_metrics.volatility_60d * 0.5, 2),
            methodology="0.5 x (short-term return x 60/20) + 0.5 x (long-term return x 60/252).",
        )

        return MultiHorizonExpectedReturn(
            short_term_20d=short_term,
            medium_term_60d=medium_term,
            long_term_12m=long_term,
        )

    def evaluate_alpha(
        self,
        multi_horizon: MultiHorizonExpectedReturn,
        hurdle: RequiredReturnHurdle,
        historical_metrics: HistoricalRiskMetrics,
        df_prices: Optional[pd.DataFrame] = None,
        df_benchmark: Optional[pd.DataFrame] = None,
    ) -> AlphaAssessment:
        """
        Calculates Ex-Ante Expected Alpha vs CAPM hurdle rate, and trailing
        realized Jensen's Alpha over the past 252 trading sessions.
        """
        # Long-term 12M ex-ante alpha
        alpha_12m = round(multi_horizon.long_term_12m.expected_return_pct - hurdle.capm_hurdle_rate, 2)

        # Prorate hurdle to 20-day basis: (Hurdle / 252) * 20
        hurdle_20d = (hurdle.capm_hurdle_rate / 252.0) * 20.0
        alpha_st = round(multi_horizon.short_term_20d.expected_return_pct - hurdle_20d, 2)

        # Expected excess return over market benchmark (assuming benchmark return = Rf + ERP)
        bench_expected_12m = hurdle.risk_free_rate + self.equity_risk_premium
        excess_market = round(multi_horizon.long_term_12m.expected_return_pct - bench_expected_12m, 2)

        # Realized Trailing 1-Year Jensen's Alpha (Date-Aligned):
        # Alpha = (R_stock_1y - Rf) - Beta * (R_bench_1y - Rf)
        realized_alpha = None
        if df_prices is not None and not df_prices.empty and df_benchmark is not None and not df_benchmark.empty:
            try:
                s_df = df_prices[["candle_datetime", "close_price"]].copy()
                s_df["date"] = pd.to_datetime(s_df["candle_datetime"]).dt.date
                s_df = s_df.drop_duplicates("date").sort_values("date")
                s_df["s_close"] = s_df["close_price"].astype(float)

                b_df = df_benchmark[["candle_datetime", "close_price"]].copy()
                b_df["date"] = pd.to_datetime(b_df["candle_datetime"]).dt.date
                b_df = b_df.drop_duplicates("date").sort_values("date")
                b_df["b_close"] = b_df["close_price"].astype(float)

                merged = pd.merge(s_df[["date", "s_close"]], b_df[["date", "b_close"]], on="date").sort_values("date").tail(252)
                if len(merged) >= 20:
                    s_start = merged["s_close"].iloc[0]
                    s_end = merged["s_close"].iloc[-1]
                    b_start = merged["b_close"].iloc[0]
                    b_end = merged["b_close"].iloc[-1]

                    ret_stock_1y = ((s_end - s_start) / s_start) * 100.0
                    ret_bench_1y = ((b_end - b_start) / b_start) * 100.0
                    rf = hurdle.risk_free_rate
                    beta = historical_metrics.beta_nifty50
                    realized_alpha = round(float((ret_stock_1y - rf) - beta * (ret_bench_1y - rf)), 2)
            except Exception as e:
                logger.debug("Failed calculating trailing realized Jensen's Alpha: %s", e)

        return AlphaAssessment(
            expected_alpha_capm_12m=alpha_12m,
            expected_alpha_short_term=alpha_st,
            expected_excess_market_return=excess_market,
            expected_excess_sector_return=None,
            realized_alpha_1y=realized_alpha,
        )

    def compute_risk_adjusted_metrics(
        self,
        multi_horizon: MultiHorizonExpectedReturn,
        historical_metrics: HistoricalRiskMetrics,
        risk_profile: RiskProfileBreakdown,
        hurdle: RequiredReturnHurdle,
        df_prices: Optional[pd.DataFrame] = None,
        df_benchmark: Optional[pd.DataFrame] = None,
    ) -> RiskAdjustedMetrics:
        """
        Calculates standardized risk-adjusted efficiency ratios:
        Sharpe, Sortino, Treynor, Calmar, Information Ratio, and Omega Ratio.
        """
        er_12m = multi_horizon.long_term_12m.expected_return_pct
        rf = hurdle.risk_free_rate
        excess_return = er_12m - rf

        # Sharpe Ratio: (E[R] - Rf) / Volatility
        vol = max(historical_metrics.volatility_252d, 1.0)
        sharpe = round(excess_return / vol, 2)

        # Sortino Ratio: (E[R] - Rf) / Downside Deviation
        dd_dev = max(historical_metrics.downside_deviation, 1.0)
        sortino = round(excess_return / dd_dev, 2)

        # Treynor Ratio: (E[R] - Rf) / Beta
        beta = max(historical_metrics.beta_nifty50, 0.10)
        treynor = round(excess_return / beta, 2)

        # Calmar Ratio: Annualized Return / Max Drawdown
        max_dd = max(historical_metrics.max_drawdown, 1.0)
        calmar = round(er_12m / max_dd, 2)

        # Comprehensive Risk-Reward Score (> 1.0 is favorable)
        rr_score = round(
            float(np.clip((er_12m / max(hurdle.adjusted_hurdle_rate, 1.0)) * (sortino / 1.0), 0.10, 5.0)),
            2,
        )

        # Information Ratio: (Excess Return vs Benchmark) / Tracking Error
        # Information Ratio & Omega Ratio
        info_ratio = None
        omega_ratio = None
        if df_prices is not None and not df_prices.empty:
            try:
                s_df = df_prices[["candle_datetime", "close_price"]].copy()
                s_df["date"] = pd.to_datetime(s_df["candle_datetime"]).dt.date
                s_df = s_df.drop_duplicates("date").sort_values("date")
                s_ret = s_df["close_price"].astype(float).pct_change().dropna().tail(252)

                # Omega Ratio relative to daily risk-free threshold
                daily_hurdle = (rf / 100.0) / 252.0
                gains = np.maximum(0.0, s_ret - daily_hurdle).sum()
                losses = np.maximum(0.0, daily_hurdle - s_ret).sum()
                if losses > 1e-6:
                    omega_ratio = round(float(gains / losses), 2)

                # Information Ratio: (Excess Return vs Benchmark) / Tracking Error
                if df_benchmark is not None and not df_benchmark.empty:
                    b_df = df_benchmark[["candle_datetime", "close_price"]].copy()
                    b_df["date"] = pd.to_datetime(b_df["candle_datetime"]).dt.date
                    b_df = b_df.drop_duplicates("date").sort_values("date")
                    b_df["b_ret"] = b_df["close_price"].astype(float).pct_change()
                    s_df["s_ret"] = s_df["close_price"].astype(float).pct_change()

                    merged = pd.merge(s_df[["date", "s_ret"]], b_df[["date", "b_ret"]], on="date").dropna().tail(252)
                    if len(merged) >= 20:
                        diff = merged["s_ret"] - merged["b_ret"]
                        te = float(np.std(diff, ddof=1) * np.sqrt(252))
                        if te > 1e-4:
                            excess_ann = float(np.mean(diff) * 252)
                            info_ratio = round(excess_ann / te, 2)
            except Exception as e:
                logger.debug("Failed computing Information/Omega ratio: %s", e)

        return RiskAdjustedMetrics(
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            treynor_ratio=treynor,
            calmar_ratio=calmar,
            risk_reward_ratio=rr_score,
            information_ratio=info_ratio,
            omega_ratio=omega_ratio,
        )
