"""
Portfolio Evaluation - Quantitative Evaluation Engine

Computes backward-looking portfolio audit metrics:
1. Realized portfolio return, volatility, and benchmark-relative risk (Beta, Tracking Error, Information Ratio).
2. Risk-adjusted efficiency (Sharpe, Sortino, Calmar).
3. Tail risk: 1D Historical VaR & CVaR (95% & 99%), Peak-to-Trough Drawdowns.
4. Diversification & Concentration (HHI, Effective Number of Assets).
5. Marginal & Percentage Contribution to Risk (PCR) per constituent.
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
import numpy as np
import pandas as pd

from backend.agents.portfolio.schema import (
    ConstituentRiskContribution,
    PortfolioEvaluationReport,
)

logger = logging.getLogger(__name__)


class EvaluationEngine:
    """Calculates risk, performance, and risk-contribution metrics for portfolio holdings."""

    def __init__(self, trading_days: int = 252):
        self.trading_days = trading_days
        self.annualization_factor = np.sqrt(trading_days)

    def evaluate(
        self,
        portfolio_id: str,
        weights: Dict[str, float],
        df_returns: pd.DataFrame,
        series_bench_returns: pd.Series,
        risk_free_rate_pct: float,
        sector_map: Dict[str, str],
        as_of_date: Optional[Any] = None,
        benchmark_symbol: str = "NIFTY 50",
        cash_weight: float = 0.0,
    ) -> PortfolioEvaluationReport:
        """
        Executes complete quantitative evaluation for a portfolio given historical daily returns.
        Accounts for cash buffer yielding risk-free rate when cash_weight > 0.
        """
        symbols = [s for s in weights.keys() if s in df_returns.columns]
        if not symbols and cash_weight <= 0:
            raise ValueError("None of the portfolio constituent symbols found in return series.")

        w_arr = np.array([weights[s] for s in symbols], dtype=float) if symbols else np.array([])
        w_stock_sum = float(np.sum(w_arr)) if len(w_arr) > 0 else 0.0
        total_alloc = w_stock_sum + max(0.0, float(cash_weight))

        if total_alloc > 0:
            # Scale proportionally so sum of stocks + cash equals exactly 1.0
            if len(w_arr) > 0:
                w_arr = w_arr / total_alloc
            eff_cash_w = max(0.0, float(cash_weight)) / total_alloc
        else:
            eff_cash_w = 0.0

        rf = float(risk_free_rate_pct)
        rf_daily = (rf / 100.0) / self.trading_days

        # Extract aligned asset return matrix (T x N)
        if symbols:
            df_aligned = df_returns[symbols].dropna()
        else:
            df_aligned = pd.DataFrame(index=df_returns.index)

        if not series_bench_returns.empty and not df_aligned.empty:
            common_idx = df_aligned.index.intersection(series_bench_returns.index)
            if len(common_idx) >= 20:
                df_aligned = df_aligned.loc[common_idx]
                b_rets = series_bench_returns.loc[common_idx].values
            else:
                b_rets = np.zeros(len(df_aligned))
        elif not series_bench_returns.empty:
            b_rets = series_bench_returns.dropna().tail(252).values
        else:
            b_rets = np.zeros(len(df_aligned)) if not df_aligned.empty else np.zeros(252)

        ret_matrix = np.asarray(df_aligned.values, dtype=float) if not df_aligned.empty else np.zeros((len(b_rets), 0))
        b_rets = np.asarray(b_rets, dtype=float)
        if len(b_rets) < 20 and len(ret_matrix) < 20:
            raise ValueError(f"Insufficient aligned trading sessions. Minimum 20 required.")

        # Portfolio daily return series including cash yield at Rf
        if len(w_arr) > 0 and ret_matrix.shape[1] > 0:
            stock_rets = np.dot(ret_matrix, w_arr)
            p_rets = np.asarray(stock_rets + (eff_cash_w * rf_daily), dtype=float)
        else:
            p_rets = np.full(len(b_rets), rf_daily, dtype=float)

        obs_count = len(p_rets)

        # 1. Performance & Volatilities
        port_ann_ret = float(np.mean(p_rets) * self.trading_days * 100.0)
        bench_ann_ret = float(np.mean(b_rets) * self.trading_days * 100.0)
        excess_ann_ret = round(port_ann_ret - bench_ann_ret, 2)

        # Compound Annual Growth Rate (CAGR)
        total_port_ret = float(np.prod(1.0 + p_rets) - 1.0)
        total_bench_ret = float(np.prod(1.0 + b_rets) - 1.0)
        ann_exponent = self.trading_days / max(obs_count, 1)
        port_cagr = float(((1.0 + total_port_ret) ** ann_exponent - 1.0) * 100.0) if total_port_ret > -1.0 else -100.0
        bench_cagr = float(((1.0 + total_bench_ret) ** ann_exponent - 1.0) * 100.0) if total_bench_ret > -1.0 else -100.0

        port_ann_vol = float(np.std(p_rets, ddof=1) * self.annualization_factor * 100.0)
        bench_ann_vol = float(np.std(b_rets, ddof=1) * self.annualization_factor * 100.0)

        # 2. Benchmark Relative Metrics (Beta & Tracking Error)
        cov_pb = np.cov(p_rets, b_rets)
        var_b = cov_pb[1, 1]
        beta = float(cov_pb[0, 1] / var_b) if var_b > 1e-8 else 1.0

        diff_rets = p_rets - b_rets
        te = float(np.std(diff_rets, ddof=1) * self.annualization_factor * 100.0)
        info_ratio = round((port_ann_ret - bench_ann_ret) / te, 2) if te > 1e-4 else 0.0

        # 3. Risk-Adjusted Ratios (Sharpe, Sortino, Calmar)
        sharpe = round((port_ann_ret - rf) / max(port_ann_vol, 1.0), 2)

        # Downside Deviation relative to Rf
        downside_diffs = np.minimum(0.0, p_rets - rf_daily)
        downside_dev = float(np.sqrt(np.mean(downside_diffs ** 2)) * self.annualization_factor * 100.0)
        sortino = round((port_ann_ret - rf) / max(downside_dev, 1.0), 2)

        # 4. Drawdowns
        cum_ret = np.cumprod(1.0 + p_rets)
        cum_max = np.maximum.accumulate(cum_ret)
        drawdowns = (cum_ret - cum_max) / cum_max * 100.0
        max_dd = float(abs(np.min(drawdowns)))
        curr_dd = float(abs(drawdowns[-1]))
        calmar = round(port_ann_ret / max(max_dd, 1.0), 2)

        # 5. Tail Risk (VaR & CVaR)
        var_95 = float(abs(np.percentile(p_rets, 5.0) * 100.0))
        var_99 = float(abs(np.percentile(p_rets, 1.0) * 100.0))

        tail_5 = p_rets[p_rets <= np.percentile(p_rets, 5.0)]
        cvar_95 = float(abs(np.mean(tail_5) * 100.0)) if len(tail_5) > 0 else var_95

        tail_1 = p_rets[p_rets <= np.percentile(p_rets, 1.0)]
        cvar_99 = float(abs(np.mean(tail_1) * 100.0)) if len(tail_1) > 0 else var_99

        # 6. Concentration & Effective Constituents (including cash buffer)
        all_weights = list(w_arr)
        if eff_cash_w > 0:
            all_weights.append(eff_cash_w)
        hhi = float(np.sum(np.array(all_weights) ** 2))
        enc = float(1.0 / hhi) if hhi > 1e-6 else float(len(symbols) + (1 if eff_cash_w > 0 else 0))

        # 7. Constituent Risk Contributions (PCR)
        cov_matrix = np.cov(ret_matrix, rowvar=False) * self.trading_days * 10000.0  # Annualized % variance
        port_var = float(np.dot(w_arr, np.dot(cov_matrix, w_arr)))
        port_sd = float(np.sqrt(max(port_var, 1e-8)))

        mcr = np.dot(cov_matrix, w_arr) / port_sd if port_sd > 1e-4 else np.zeros(len(symbols))
        pcr = (w_arr * mcr) / port_sd if port_sd > 1e-4 else np.full(len(symbols), 1.0 / len(symbols))
        pcr = np.maximum(0.0, pcr)
        pcr_sum = np.sum(pcr)
        pcr = pcr / pcr_sum if pcr_sum > 0 else np.full(len(symbols), 1.0 / len(symbols))

        holdings_list: List[ConstituentRiskContribution] = []
        top_return_contribs = []
        top_risk_contribs = []

        for idx, sym in enumerate(symbols):
            w = float(w_arr[idx])
            asset_ret = float(np.mean(ret_matrix[:, idx]) * self.trading_days * 100.0)
            asset_pcr = float(pcr[idx] * 100.0)
            asset_mcr = float(mcr[idx])

            holdings_list.append(
                ConstituentRiskContribution(
                    symbol=sym,
                    weight=round(w, 4),
                    marginal_contribution_to_risk=round(asset_mcr, 2),
                    percentage_contribution_to_risk=round(asset_pcr, 2),
                    trailing_1y_return=round(asset_ret, 2),
                )
            )

            # Return contribution = weight * asset_return
            ret_contrib = round(w * asset_ret, 2)
            top_return_contribs.append({"symbol": sym, "weight": round(w, 4), "return_contribution_pct": ret_contrib})
            top_risk_contribs.append({"symbol": sym, "weight": round(w, 4), "risk_contribution_pct": round(asset_pcr, 2)})

        # Sort rankings
        top_return_contribs.sort(key=lambda x: x["return_contribution_pct"], reverse=True)
        top_risk_contribs.sort(key=lambda x: x["risk_contribution_pct"], reverse=True)

        # 8. Sector Exposures
        sector_exp: Dict[str, float] = {}
        for idx, sym in enumerate(symbols):
            sec = sector_map.get(sym, "General")
            sector_exp[sec] = sector_exp.get(sec, 0.0) + float(w_arr[idx])
        if eff_cash_w > 0:
            sector_exp["Cash"] = round(eff_cash_w, 4)
        sector_exp = {k: round(v, 4) for k, v in sector_exp.items()}

        from datetime import datetime, date
        report_date = as_of_date if isinstance(as_of_date, date) else date.today()

        return PortfolioEvaluationReport(
            portfolio_id=portfolio_id,
            as_of_date=report_date,
            timestamp=datetime.now(),
            benchmark_symbol=benchmark_symbol,
            risk_free_rate=round(rf, 2),
            observation_sessions=obs_count,
            historical_annual_return=round(port_ann_ret, 2),
            cagr_annual_return=round(port_cagr, 2),
            benchmark_annual_return=round(bench_ann_ret, 2),
            benchmark_cagr_annual_return=round(bench_cagr, 2),
            excess_annual_return=excess_ann_ret,
            annualized_volatility=round(port_ann_vol, 2),
            benchmark_volatility=round(bench_ann_vol, 2),
            beta_nifty50=round(beta, 2),
            tracking_error=round(te, 2),
            information_ratio=info_ratio,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            calmar_ratio=calmar,
            max_drawdown=round(max_dd, 2),
            current_drawdown=round(curr_dd, 2),
            var_95_1d=round(var_95, 2),
            var_99_1d=round(var_99, 2),
            cvar_95_1d=round(cvar_95, 2),
            cvar_99_1d=round(cvar_99, 2),
            herfindahl_index=round(hhi, 4),
            effective_number_of_assets=round(enc, 2),
            holdings=holdings_list,
            sector_exposures=sector_exp,
            top_contributors_to_return=top_return_contribs,
            top_contributors_to_risk=top_risk_contribs,
            warnings=[],
        )
