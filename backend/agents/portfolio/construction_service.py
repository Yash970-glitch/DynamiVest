"""
Portfolio Construction Service

Orchestrates candidate universe resolution, fetches security-level expected returns
and risk metrics from Risk & Reward Agent, computes aligned sample covariance matrices
from historical price candles, queries official RBI G-Sec risk-free rate, executes
constrained optimization, and persists versioned snapshots to AgentEvidenceStore.
"""

import logging
from datetime import date, datetime
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd

from backend.database.connection import get_connection
from backend.agents.common.evidence_store import AgentEvidenceStore
from backend.providers.rbi.gsec_client import RBIGSecClient
from backend.agents.risk_reward.service import RiskRewardService
from backend.agents.portfolio.schema import (
    PortfolioConstraints,
    AssetAllocation,
    AlternativeOptimizationSummary,
    PortfolioConstructionReport,
)
from backend.agents.portfolio.optimization_engine import OptimizationEngine

logger = logging.getLogger(__name__)


class PortfolioConstructionService:
    """Service responsible for optimal portfolio asset allocation under real-world constraints."""

    def __init__(self, connection=None, auto_orchestrate: bool = True):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()
        self.auto_orchestrate = auto_orchestrate
        self.evidence_store = AgentEvidenceStore(connection=self.connection)
        self.gsec_client = RBIGSecClient()
        self.risk_reward_service = RiskRewardService(
            connection=self.connection,
            auto_orchestrate=auto_orchestrate,
        )
        self.opt_engine = OptimizationEngine()

    def _ensure_connection(self):
        if self.connection is None or getattr(self.connection, "closed", 0) != 0:
            self.connection = get_connection()

    def construct_portfolio(
        self,
        universe: List[str],
        objective: str = "MAX_SHARPE",
        constraints: Optional[PortfolioConstraints] = None,
        current_holdings: Optional[Dict[str, float]] = None,
        as_of_date: Optional[date] = None,
        portfolio_id: str = "OPTIMIZED_PORTFOLIO",
        benchmark_symbol: str = "NIFTY 50",
    ) -> PortfolioConstructionReport:
        """
        Constructs an optimal portfolio allocation for the given candidate universe.
        """
        self._ensure_connection()
        constraints = constraints or PortfolioConstraints()
        current_holdings = current_holdings or {}
        warnings: List[str] = []

        if len(universe) < 2:
            raise ValueError("Portfolio construction requires at least 2 candidate securities.")

        cursor = self.connection.cursor()
        try:
            # 1. Resolve Company and Sector Details for Universe
            clean_syms = [s.strip().upper() for s in universe]
            cursor.execute(
                """
                SELECT c.company_id, c.symbol, c.company_name, COALESCE(s.sector_name, 'General')
                FROM companies c
                LEFT JOIN sectors s ON c.sector_id = s.sector_id
                WHERE UPPER(c.symbol) = ANY(%s)
                   OR REPLACE(UPPER(c.company_name), ' ', '') = ANY(%s);
                """,
                (clean_syms, clean_syms),
            )
            rows = cursor.fetchall()
            if not rows:
                raise ValueError(f"None of the universe symbols {universe} found in companies database.")

            company_info = {}
            for r in rows:
                c_id, sym, name, sec = r
                info = {"company_id": c_id, "symbol": sym.upper(), "name": name, "sector": sec}
                company_info[sym.upper()] = info
                # Also alias stripped name so input clean_sym can resolve canonical symbol
                stripped_name = name.replace(" ", "").upper()
                if stripped_name not in company_info:
                    company_info[stripped_name] = info

            # Map input symbols to canonical symbols
            valid_symbols = []
            for s in clean_syms:
                if s in company_info:
                    canonical_sym = company_info[s]["symbol"]
                    if canonical_sym not in valid_symbols:
                        valid_symbols.append(canonical_sym)

            if len(valid_symbols) < 2:
                raise ValueError(
                    f"Only {len(valid_symbols)} valid symbol(s) found out of {len(clean_syms)}. Minimum 2 required."
                )

            # 2. Retrieve Security-Level Expected Returns & Risk Metrics from Risk & Reward Agent
            exp_returns: Dict[str, float] = {}
            volatilities: Dict[str, float] = {}
            betas: Dict[str, float] = {}
            evidence_refs: Dict[str, Any] = {}

            for sym in valid_symbols:
                rr_report = self.risk_reward_service.assess_security_report(
                    symbol=sym,
                    as_of_date=as_of_date,
                    auto_orchestrate=self.auto_orchestrate,
                )
                if rr_report and rr_report.expected_return and rr_report.expected_return.long_term_12m:
                    exp_ret = float(rr_report.expected_return.long_term_12m.expected_return_pct)
                    vol = float(rr_report.historical_risk.volatility_252d)
                    beta = float(rr_report.historical_risk.beta_nifty50)
                    evidence_refs[sym] = {
                        "analysis_id": f"RR_{sym}_{as_of_date or date.today()}",
                        "hurdle_capm": rr_report.required_return.capm_hurdle_rate,
                        "expected_alpha": rr_report.alpha_assessment.expected_alpha_capm_12m,
                    }
                else:
                    # No made-up expected return: a stock without an assessment is
                    # excluded from optimisation instead of being given a flat 12%.
                    warnings.append(
                        f"Risk & Reward assessment missing or incomplete for {sym}; excluded from optimisation."
                    )
                    evidence_refs[sym] = {"status": "EXCLUDED_NO_ASSESSMENT"}
                    continue

                exp_returns[sym] = exp_ret
                volatilities[sym] = vol
                betas[sym] = beta

            valid_symbols = [s for s in valid_symbols if s in exp_returns]
            if len(valid_symbols) < 2:
                raise ValueError(
                    "Fewer than 2 candidates have a Risk & Reward assessment; cannot optimise."
                )

            # 3. Pull Historical Price History to Build Date-Aligned Daily Returns & Covariance
            company_ids = [company_info[s]["company_id"] for s in valid_symbols]
            cursor.execute(
                """
                SELECT company_id, candle_datetime, close_price
                FROM price_history_clean
                WHERE company_id = ANY(%s) AND timeframe = '1d'
                ORDER BY candle_datetime ASC;
                """,
                (company_ids,),
            )
            price_rows = cursor.fetchall()
            if not price_rows:
                raise ValueError("No price history records found for candidate universe.")

            df_raw = pd.DataFrame(price_rows, columns=["company_id", "candle_datetime", "close_price"])
            df_raw["candle_datetime"] = pd.to_datetime(df_raw["candle_datetime"]).dt.date
            df_raw["close_price"] = df_raw["close_price"].astype(float)

            # Map company_id back to canonical symbol
            id_to_sym = {v["company_id"]: v["symbol"] for v in company_info.values()}
            df_raw["symbol"] = df_raw["company_id"].map(id_to_sym)

            # Filter as-of date to prevent look-ahead bias
            if as_of_date is not None:
                as_of_d = as_of_date if isinstance(as_of_date, date) else pd.to_datetime(as_of_date).date()
                df_raw = df_raw[df_raw["candle_datetime"] <= as_of_d]

            # Pivot to Date x Symbol price matrix
            df_piv = df_raw.pivot_table(index="candle_datetime", columns="symbol", values="close_price")
            # Daily percentage returns
            df_daily_rets = df_piv.pct_change().dropna().tail(252)

            # Retain symbols that have at least 20 aligned return points
            available_symbols = [s for s in valid_symbols if s in df_daily_rets.columns and df_daily_rets[s].count() >= 20]
            if len(available_symbols) < 2:
                raise ValueError(
                    f"Insufficient overlapping historical price returns ({len(available_symbols)} assets). Minimum 2 required."
                )

            df_daily_rets = df_daily_rets[available_symbols].dropna()
            eval_date = df_piv.index[-1] if not df_piv.empty else (as_of_date or date.today())

            # 4. Build Annualized Percentage Covariance Matrix
            # Returns in percent: r_pct = r * 100
            # Annualized Covariance = cov(r_pct) * 252
            daily_rets_pct = df_daily_rets * 100.0
            cov_matrix = daily_rets_pct.cov().values * 252.0

            mu_vec = np.array([exp_returns[s] for s in available_symbols], dtype=float)
            sector_map = {s: company_info[s]["sector"] for s in available_symbols}

            # 5. Query Empirical Risk-Free Rate
            rf_decimal = self.gsec_client.get_rate_for_date(eval_date, conn=self.connection)
            risk_free_rate = float(rf_decimal) if rf_decimal is not None else 7.14

            # 6. Execute Primary Optimization
            primary_opt = self.opt_engine.optimize(
                symbols=available_symbols,
                expected_returns=mu_vec,
                covariance_matrix=cov_matrix,
                sector_map=sector_map,
                constraints=constraints,
                risk_free_rate=risk_free_rate,
                objective=objective,
            )

            # 7. Execute Alternative Optimizations for Comparison
            alt_objectives = ["MAX_SHARPE", "MIN_VOLATILITY", "RISK_PARITY", "EQUAL_WEIGHT"]
            alternatives: List[AlternativeOptimizationSummary] = []
            for alt_obj in alt_objectives:
                try:
                    alt_res = self.opt_engine.optimize(
                        symbols=available_symbols,
                        expected_returns=mu_vec,
                        covariance_matrix=cov_matrix,
                        sector_map=sector_map,
                        constraints=constraints,
                        risk_free_rate=risk_free_rate,
                        objective=alt_obj,
                    )
                    # Diversification ratio = weighted sum of asset vol / portfolio vol
                    asset_vols = [volatilities[s] for s in available_symbols]
                    w_vec = alt_res["weights_array"]
                    weighted_vol = float(np.dot(w_vec, asset_vols))
                    div_ratio = round(weighted_vol / max(alt_res["expected_volatility"], 1e-4), 2)

                    alternatives.append(
                        AlternativeOptimizationSummary(
                            objective=alt_obj,
                            expected_return=alt_res["expected_return"],
                            expected_volatility=alt_res["expected_volatility"],
                            sharpe_ratio=alt_res["sharpe_ratio"],
                            diversification_ratio=div_ratio,
                            weights=alt_res["weights"],
                        )
                    )
                except Exception as ex:
                    logger.debug("Failed alternative optimization %s: %s", alt_obj, ex)

            # 8. Compute Allocations, Rebalance Trade Deltas & Turnover
            allocations: List[AssetAllocation] = []
            target_weights = primary_opt["weights"]
            pcr_weights = primary_opt["percentage_risk_contributions"]

            total_turnover = 0.0
            for sym in available_symbols:
                tgt_w = target_weights.get(sym, 0.0)
                curr_w = float(current_holdings.get(sym, 0.0))
                delta_w = round(tgt_w - curr_w, 4)
                total_turnover += abs(delta_w)

                allocations.append(
                    AssetAllocation(
                        symbol=sym,
                        company_name=company_info[sym]["name"],
                        company_id=company_info[sym]["company_id"],
                        sector_name=company_info[sym]["sector"],
                        target_weight=round(tgt_w, 4),
                        current_weight=round(curr_w, 4),
                        trade_delta_weight=delta_w,
                        expected_return_12m=round(exp_returns[sym], 2),
                        annualized_volatility=round(volatilities[sym], 2),
                        beta_nifty50=round(betas[sym], 2),
                        percentage_risk_contribution=round(pcr_weights.get(sym, 0.0) * 100.0, 2),
                    )
                )

            # Sort allocations by target weight descending
            allocations.sort(key=lambda a: a.target_weight, reverse=True)
            est_turnover = round(0.5 * total_turnover, 4)

            # Sector aggregation
            sector_allocs: Dict[str, float] = {}
            for a in allocations:
                sec = a.sector_name
                sector_allocs[sec] = round(sector_allocs.get(sec, 0.0) + a.target_weight, 4)

            # Concentration indices
            w_arr = np.array([a.target_weight for a in allocations])
            hhi = float(np.sum(w_arr ** 2))
            enc = float(1.0 / hhi) if hhi > 1e-6 else float(len(allocations))

            report = PortfolioConstructionReport(
                portfolio_id=portfolio_id,
                as_of_date=eval_date,
                timestamp=datetime.now(),
                objective=objective.upper(),
                risk_free_rate=round(risk_free_rate, 2),
                benchmark_symbol=benchmark_symbol,
                expected_annual_return=primary_opt["expected_return"],
                expected_annual_volatility=primary_opt["expected_volatility"],
                expected_sharpe_ratio=primary_opt["sharpe_ratio"],
                effective_number_of_assets=round(enc, 2),
                herfindahl_index=round(hhi, 4),
                estimated_turnover=est_turnover,
                allocations=allocations,
                sector_allocations=sector_allocs,
                constraints_applied=constraints,
                alternatives_comparison=alternatives,
                evidence_references=evidence_refs,
                warnings=warnings,
            )

            # 9. Persist Machine-Readable Snapshot to AgentEvidenceStore
            try:
                self.evidence_store.save_analysis(
                    entity_id=portfolio_id,
                    agent_type="PORTFOLIO_CONSTRUCTION",
                    structured_output=report.to_dict(),
                    data_as_of=eval_date,
                    company_id=None,
                    entity_type="PORTFOLIO",
                    agent_version="1.0",
                    confidence_score=0.90,
                    input_lineage=evidence_refs,
                )
            except Exception as ex:
                logger.warning("Failed persisting Portfolio Construction snapshot to evidence store: %s", ex)

            return report

        finally:
            cursor.close()

    def close(self):
        """Closes resources and connections if owned."""
        if not self._external_conn and self.connection and getattr(self.connection, "closed", 0) == 0:
            self.connection.close()
        self.risk_reward_service.close()
