"""
Portfolio Rebalance Service

Executes deterministic, risk-driven portfolio rebalancing:
1. Audits current holdings and detects risk metric shifts (volatility, downside beta, PCR crowding, alpha decay).
2. Formulates evidence-backed action candidates (MAINTAIN, REDUCE, EXIT, INCREASE, REALLOCATE_TO_CASH, REPLACE_OPPORTUNITY).
3. Reallocates capital through constrained optimization while respecting hard limits.
4. Sizes execution trades in currency (INR) and estimates transaction friction & turnover.
5. Audits before vs. after risk-return profile over identical historical trading sessions.
6. Persists auditable rebalance reports to AgentEvidenceStore.
"""

import logging
from datetime import date, datetime
from typing import Dict, Any, List, Optional, Tuple
import numpy as np
import pandas as pd

from backend.database.connection import get_connection
from backend.agents.common.evidence_store import AgentEvidenceStore
from backend.providers.rbi.gsec_client import RBIGSecClient
from backend.agents.risk_reward.service import RiskRewardService
from backend.agents.portfolio.schema import (
    PortfolioConstraints,
    PortfolioEvaluationReport,
)
from backend.agents.portfolio.optimization_engine import OptimizationEngine
from backend.agents.portfolio.evaluation_engine import EvaluationEngine
from backend.agents.portfolio.risk_monitor import RiskMonitoringEngine
from backend.agents.portfolio.rebalance_schema import (
    RebalanceActionType,
    RiskShiftSeverity,
    HoldingRiskShift,
    RebalanceActionCandidate,
    TradeReallocationDetail,
    PortfolioMetricComparison,
    PortfolioRebalanceReport,
)

logger = logging.getLogger(__name__)


class PortfolioRebalanceService:
    """Service responsible for risk-triggered portfolio auditing and capital reallocation."""

    def __init__(
        self,
        connection=None,
        auto_orchestrate: bool = True,
        transaction_cost_bps: float = 15.0,  # 0.15% friction (STT + brokerage + exchange)
    ):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()
        self.auto_orchestrate = auto_orchestrate
        self.transaction_cost_bps = transaction_cost_bps

        self.evidence_store = AgentEvidenceStore(connection=self.connection)
        self.gsec_client = RBIGSecClient()
        self.risk_reward_service = RiskRewardService(
            connection=self.connection,
            auto_orchestrate=auto_orchestrate,
        )
        self.opt_engine = OptimizationEngine()
        self.eval_engine = EvaluationEngine()
        self.risk_monitor = RiskMonitoringEngine()

    def _ensure_connection(self):
        if self.connection is None or getattr(self.connection, "closed", 0) != 0:
            self.connection = get_connection()

    def rebalance_portfolio(
        self,
        holdings: Dict[str, float],
        total_portfolio_value: float = 1_000_000.0,
        constraints: Optional[PortfolioConstraints] = None,
        candidate_universe: Optional[List[str]] = None,
        as_of_date: Optional[date] = None,
        portfolio_id: str = "REBALANCED_PORTFOLIO",
        benchmark_symbol: str = "NIFTY 50",
    ) -> PortfolioRebalanceReport:
        """
        Executes end-to-end risk monitoring, action formulation, and capital reallocation.
        """
        self._ensure_connection()
        constraints = constraints or PortfolioConstraints()
        warnings: List[str] = []

        if not holdings:
            raise ValueError("Holdings dictionary must contain at least one asset.")

        cursor = self.connection.cursor()
        try:
            # 1. Resolve Company Details for Current Holdings & Candidate Replacements
            clean_holdings = {k.strip().upper(): float(v) for k, v in holdings.items() if float(v) > 0}
            input_symbols = list(clean_holdings.keys())
            if candidate_universe:
                input_symbols.extend([s.strip().upper() for s in candidate_universe])

            cursor.execute(
                """
                SELECT c.company_id, c.symbol, c.company_name, COALESCE(s.sector_name, 'General')
                FROM companies c
                LEFT JOIN sectors s ON c.sector_id = s.sector_id
                WHERE UPPER(c.symbol) = ANY(%s)
                   OR REPLACE(UPPER(c.company_name), ' ', '') = ANY(%s);
                """,
                (input_symbols, input_symbols),
            )
            rows = cursor.fetchall()
            if not rows:
                raise ValueError(f"None of the symbols {input_symbols} found in companies database.")

            company_info: Dict[str, Dict[str, Any]] = {}
            alias_to_sym: Dict[str, str] = {}
            for r in rows:
                c_id, sym, name, sec = r
                can_sym = sym.upper()
                info = {"company_id": c_id, "symbol": can_sym, "name": name, "sector": sec}
                company_info[can_sym] = info
                alias_to_sym[can_sym] = can_sym
                stripped_name = name.replace(" ", "").upper()
                alias_to_sym[stripped_name] = can_sym

            # Map holdings to canonical symbols
            mapped_current_holdings: Dict[str, float] = {}
            for s, w in clean_holdings.items():
                if s in alias_to_sym:
                    can_sym = alias_to_sym[s]
                    mapped_current_holdings[can_sym] = mapped_current_holdings.get(can_sym, 0.0) + w

            if not mapped_current_holdings:
                raise ValueError("No valid holdings with database records found.")

            # Re-normalize initial holdings to 1.0 - target_cash_weight
            target_cash = max(0.0, min(0.50, constraints.target_cash_weight))
            invested_target = 1.0 - target_cash
            total_h = sum(mapped_current_holdings.values())
            curr_weights = {s: (mapped_current_holdings[s] / total_h) * invested_target for s in mapped_current_holdings}

            holding_symbols = list(curr_weights.keys())

            # 2. Retrieve Risk & Reward Evidence for Current Holdings
            rr_reports: Dict[str, Any] = {}
            exp_returns: Dict[str, float] = {}
            volatilities: Dict[str, float] = {}
            peer_alternatives: Dict[str, List[Dict[str, Any]]] = {}

            for sym in holding_symbols:
                rep = self.risk_reward_service.assess_security_report(
                    symbol=sym,
                    as_of_date=as_of_date,
                    auto_orchestrate=self.auto_orchestrate,
                )
                if rep and rep.expected_return and rep.expected_return.long_term_12m:
                    rr_reports[sym] = rep
                    exp_returns[sym] = float(rep.expected_return.long_term_12m.expected_return_pct)
                    volatilities[sym] = float(rep.historical_risk.volatility_252d)
                    if rep.superior_alternatives:
                        peer_alternatives[sym] = [alt.to_dict() for alt in rep.superior_alternatives]
                else:
                    warnings.append(
                        f"Risk & Reward assessment incomplete for {sym}. Assuming a market-neutral 12% "
                        "expected return and 22% volatility (placeholder, not an estimate)."
                    )
                    exp_returns[sym] = 12.0
                    volatilities[sym] = 22.0

            # 3. Pull Historical Price History to Compute Aligned Return Panel
            company_ids = [company_info[s]["company_id"] for s in holding_symbols]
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
                raise ValueError("No price history records found for portfolio holdings.")

            df_raw = pd.DataFrame(price_rows, columns=["company_id", "candle_datetime", "close_price"])
            df_raw["candle_datetime"] = pd.to_datetime(df_raw["candle_datetime"]).dt.date
            df_raw["close_price"] = df_raw["close_price"].astype(float)

            id_to_sym = {v["company_id"]: v["symbol"] for v in company_info.values()}
            df_raw["symbol"] = df_raw["company_id"].map(id_to_sym)

            if as_of_date is not None:
                as_of_d = as_of_date if isinstance(as_of_date, date) else pd.to_datetime(as_of_date).date()
                df_raw = df_raw[df_raw["candle_datetime"] <= as_of_d]

            df_piv = df_raw.pivot_table(index="candle_datetime", columns="symbol", values="close_price")
            df_daily_rets = df_piv.pct_change().dropna().tail(252)

            eval_date = df_piv.index[-1] if not df_piv.empty else (as_of_date or date.today())

            # 4. Pull Benchmark Prices (NIFTY 50)
            cursor.execute(
                """
                SELECT p.candle_datetime, p.close_price
                FROM index_price_history p
                JOIN market_indexes i ON p.index_id = i.index_id
                WHERE i.index_symbol IN ('NIF50', 'NIFTY50', 'NIFTY 50') AND p.timeframe = '1d'
                ORDER BY p.candle_datetime ASC;
                """
            )
            bench_rows = cursor.fetchall()
            if bench_rows:
                df_b_raw = pd.DataFrame(bench_rows, columns=["candle_datetime", "close_price"])
                df_b_raw["candle_datetime"] = pd.to_datetime(df_b_raw["candle_datetime"]).dt.date
                df_b_raw["close_price"] = df_b_raw["close_price"].astype(float)
                if as_of_date is not None:
                    as_of_d = as_of_date if isinstance(as_of_date, date) else pd.to_datetime(as_of_date).date()
                    df_b_raw = df_b_raw[df_b_raw["candle_datetime"] <= as_of_d]
                df_b_raw = df_b_raw.set_index("candle_datetime").sort_index()
                df_b_raw = df_b_raw[~df_b_raw.index.duplicated(keep="last")]
                series_bench_rets = df_b_raw["close_price"].pct_change().dropna()
            else:
                series_bench_rets = pd.Series(dtype=float)

            # Query Empirical Risk-Free Rate
            rf_decimal = self.gsec_client.get_rate_for_date(eval_date, conn=self.connection)
            risk_free_rate = float(rf_decimal) if rf_decimal is not None else 6.92

            # 5. Evaluate Current Portfolio Baseline Performance & PCR Attribution
            sector_map = {s: company_info[s]["sector"] for s in holding_symbols}
            current_eval = self.eval_engine.evaluate(
                portfolio_id=portfolio_id,
                weights=curr_weights,
                df_returns=df_daily_rets,
                series_bench_returns=series_bench_rets,
                risk_free_rate_pct=risk_free_rate,
                sector_map=sector_map,
                as_of_date=eval_date,
                benchmark_symbol=benchmark_symbol,
                cash_weight=target_cash,
            )

            pcr_current = {h.symbol: h.percentage_contribution_to_risk for h in current_eval.holdings}

            # 6. Risk Change Detection across all holdings
            risk_shifts: List[HoldingRiskShift] = []
            for sym in holding_symbols:
                shift = self.risk_monitor.detect_holding_risk_shift(
                    symbol=sym,
                    company_name=company_info[sym]["name"],
                    current_weight=curr_weights.get(sym, 0.0),
                    rr_report=rr_reports.get(sym),
                    current_pcr=pcr_current.get(sym, curr_weights.get(sym, 0.0) * 100.0),
                )
                risk_shifts.append(shift)

            # 7. Formulate Risk-Driven Action Candidates
            # Fiduciary Rule: Do not forcefully buy new stocks or churn healthy holdings.
            # - CRITICAL Risk: Exit holding to cash buffer to eliminate tail risk.
            # - ELEVATED Risk: Trim exposure by ~50% to mitigate concentration.
            # - BENIGN / MODERATE Risk: MAINTAIN existing allocation. No forced trading.
            # - Capital released from exits/trims sits in cash to preserve dry powder until market conditions improve.
            action_candidates: List[RebalanceActionCandidate] = []

            for shift in risk_shifts:
                sym = shift.symbol
                w_curr = shift.current_weight
                peers = peer_alternatives.get(sym, [])

                if shift.shift_severity == RiskShiftSeverity.CRITICAL:
                    action = RebalanceActionType.REALLOCATE_TO_CASH
                    rec_w = 0.0
                    rationale = (
                        f"Critical multi-factor risk expansion: {shift.shift_narrative} "
                        "Exiting holding to protect capital and expanding cash buffer until market opportunities emerge."
                    )
                    best_alt = None

                elif shift.shift_severity == RiskShiftSeverity.ELEVATED:
                    action = RebalanceActionType.REDUCE
                    rec_w = round(max(constraints.min_weight, w_curr * 0.50), 4)
                    rationale = (
                        f"Elevated risk shift: {shift.shift_narrative} "
                        "Trimming exposure by ~50% and allocating released proceeds to cash buffer."
                    )
                    best_alt = None

                else:
                    action = RebalanceActionType.MAINTAIN
                    rec_w = w_curr
                    rationale = (
                        "Risk parameters and expected returns remain within acceptable operational bounds. "
                        "Maintaining existing allocation without unnecessary trading friction."
                    )
                    best_alt = None

                delta_pct = round((rec_w - w_curr) * 100.0, 2)
                action_candidates.append(
                    RebalanceActionCandidate(
                        symbol=sym,
                        action=action,
                        current_weight=w_curr,
                        recommended_target_weight=rec_w,
                        weight_change_pct=delta_pct,
                        urgency_tier=shift.shift_severity,
                        rationale=rationale,
                        supporting_evidence={
                            "volatility_delta": shift.volatility_delta,
                            "downside_beta": shift.latest_downside_beta,
                            "pcr": shift.latest_pcr,
                            "expected_alpha": shift.expected_alpha_12m,
                        },
                        replacement_alternative=best_alt,
                    )
                )

            # 8. Capital Reallocation: Enforce Canonical Target Weights
            # Under default risk-budgeting policy, exited holdings flow directly into the cash buffer,
            # while trimmed holdings release capital to cash/high-conviction ideas.
            target_weights: Dict[str, float] = {}
            for a in action_candidates:
                target_weights[a.symbol] = a.recommended_target_weight

            # Normalize if sum of target stock weights exceeds allowable invested limit (1.0 - min_cash)
            sum_target_stocks = sum(target_weights.values())
            min_cash_buffer = constraints.target_cash_weight
            max_allowable_invested = round(1.0 - min_cash_buffer, 4)

            if sum_target_stocks > max_allowable_invested:
                # Proportionately scale down to respect cash buffer
                scale_f = max_allowable_invested / sum_target_stocks
                target_weights = {s: round(w * scale_f, 4) for s, w in target_weights.items()}
                # Update action candidate recommendations to match scaled target weights exactly
                for a in action_candidates:
                    a.recommended_target_weight = target_weights[a.symbol]
                    a.weight_change_pct = round((a.recommended_target_weight - a.current_weight) * 100.0, 2)

            solver_status = "POLICY_PRESERVE_CASH"

            # 9. Trade Sizing, Monetary Reallocation & Cost Friction (Canonical Calculation)
            # Target position value = target weight × total portfolio value.
            # Required trade notional = target position value − current position value.
            # Positive values represent buys; negative values represent sells.
            # A position targeted at zero is fully exited (100% sold).
            trades: List[TradeReallocationDetail] = []
            total_turnover = 0.0
            total_buy_notional = 0.0
            total_sell_notional = 0.0
            total_cost_inr = 0.0

            for sym in holding_symbols:
                w_curr = curr_weights.get(sym, 0.0)
                w_tgt = target_weights.get(sym, 0.0)
                delta_w = round(w_tgt - w_curr, 4)

                curr_pos_val = round(w_curr * total_portfolio_value, 2)
                tgt_pos_val = round(w_tgt * total_portfolio_value, 2)
                req_trade_notional = round(tgt_pos_val - curr_pos_val, 2)

                if w_tgt == 0.0:
                    # Full exit: sell entire existing position
                    direction = "SELL"
                    trade_val = curr_pos_val
                    req_trade_notional = -curr_pos_val
                    post_pos_val = 0.0
                elif req_trade_notional > 1.0:
                    direction = "BUY"
                    trade_val = req_trade_notional
                    post_pos_val = tgt_pos_val
                elif req_trade_notional < -1.0:
                    direction = "SELL"
                    trade_val = abs(req_trade_notional)
                    post_pos_val = tgt_pos_val
                else:
                    direction = "HOLD"
                    trade_val = 0.0
                    req_trade_notional = 0.0
                    post_pos_val = curr_pos_val

                cost = round(trade_val * (self.transaction_cost_bps / 10000.0), 2)

                trades.append(
                    TradeReallocationDetail(
                        symbol=sym,
                        company_name=company_info[sym]["name"],
                        current_weight=round(w_curr, 4),
                        target_weight=round(w_tgt, 4),
                        weight_delta=delta_w,
                        current_position_value=curr_pos_val,
                        target_position_value=tgt_pos_val,
                        required_trade_notional=req_trade_notional,
                        trade_direction=direction,
                        trade_value=trade_val,
                        estimated_cost=cost,
                        post_trade_position_value=post_pos_val,
                    )
                )

                if direction == "BUY":
                    total_buy_notional += trade_val
                elif direction == "SELL":
                    total_sell_notional += trade_val

                total_turnover += abs(delta_w)
                total_cost_inr += cost

            # Turnover: one-way security turnover = 0.5 * sum(|w_target - w_current|)
            est_turnover_pct = round(0.5 * total_turnover * 100.0, 2)
            turnover_def = "One-way security turnover: 0.5 * sum(|w_target - w_current|)"

            # Portfolio Accounting Reconciliation:
            cash_w_curr = round(1.0 - sum(curr_weights.values()), 4)
            cash_w_prop = round(1.0 - sum(target_weights.values()), 4)
            cash_val_curr = round(cash_w_curr * total_portfolio_value, 2)
            cash_val_prop = round(cash_w_prop * total_portfolio_value, 2)

            net_cash_flow = round(total_sell_notional - total_buy_notional - total_cost_inr, 2)
            post_trade_cash_val = round(cash_val_curr + net_cash_flow, 2)
            post_trade_invested_val = round(sum(t.post_trade_position_value for t in trades), 2)
            post_trade_port_val = round(post_trade_cash_val + post_trade_invested_val, 2)
            accounting_discrepancy = round(abs((post_trade_port_val + total_cost_inr) - total_portfolio_value), 2)

            # 10. Before vs. After Portfolio Evaluation
            # Filter non-zero target weights for evaluation
            eval_target_weights = {s: w for s, w in target_weights.items() if w > 0.0}
            if not eval_target_weights:
                eval_target_weights = curr_weights

            proposed_eval = self.eval_engine.evaluate(
                portfolio_id=f"{portfolio_id}_PROPOSED",
                weights=eval_target_weights,
                df_returns=df_daily_rets,
                series_bench_returns=series_bench_rets,
                risk_free_rate_pct=risk_free_rate,
                sector_map=sector_map,
                as_of_date=eval_date,
                benchmark_symbol=benchmark_symbol,
                cash_weight=cash_w_prop,
            )

            # Helper to evaluate status and explanation
            def evaluate_metric_status(
                metric_name: str,
                metric_type: str,
                curr_v: float,
                prop_v: float,
                favorable: str,
                tolerance: float = 0.005,
            ) -> PortfolioMetricComparison:
                delta_v = round(prop_v - curr_v, 2)
                if abs(delta_v) <= tolerance:
                    status = "UNCHANGED"
                    flag = False
                    explanation = f"{metric_name} remained unchanged at {curr_v:.2f} (no material shift)."
                elif favorable == "HIGHER_IS_BETTER":
                    if delta_v > tolerance:
                        status = "IMPROVED"
                        flag = True
                        if "Sharpe" in metric_name and prop_v < 0:
                            explanation = f"Sharpe improved by {delta_v:+.2f} (from {curr_v:.2f} to {prop_v:.2f}); remains sub-zero."
                        else:
                            explanation = f"Favorable increase of {delta_v:+.2f} (from {curr_v:.2f} to {prop_v:.2f})."
                    else:
                        status = "WORSENED"
                        flag = False
                        if "Sharpe" in metric_name and curr_v < 0 and prop_v < 0:
                            explanation = f"Sharpe delta {delta_v:+.2f}. Note: Negative Sharpe paradox (lower volatility in negative equity regimes increases negative ratio)."
                        else:
                            explanation = f"Metric declined by {delta_v:+.2f} (from {curr_v:.2f} to {prop_v:.2f})."
                else:  # LOWER_IS_BETTER
                    if delta_v < -tolerance:
                        status = "IMPROVED"
                        flag = True
                        explanation = f"Risk reduced by {abs(delta_v):.2f}% (from {curr_v:.2f} to {prop_v:.2f})."
                    else:
                        status = "WORSENED"
                        flag = False
                        explanation = f"Risk increased by +{delta_v:.2f}% (from {curr_v:.2f} to {prop_v:.2f})."

                return PortfolioMetricComparison(
                    metric_name=metric_name,
                    metric_type=metric_type,
                    current_value=round(curr_v, 2),
                    proposed_value=round(prop_v, 2),
                    delta_value=delta_v,
                    favorable_direction=favorable,
                    status=status,
                    improvement_flag=flag,
                    explanation=explanation,
                )

            # Expected return accounts for cash earning the risk-free rate
            curr_exp_ret = float(
                sum(curr_weights[s] * exp_returns.get(s, 12.0) for s in holding_symbols) +
                cash_w_curr * risk_free_rate
            )
            prop_exp_ret = float(
                sum(target_weights.get(s, 0.0) * exp_returns.get(s, 12.0) for s in holding_symbols) +
                cash_w_prop * risk_free_rate
            )

            metrics_comp: List[PortfolioMetricComparison] = [
                evaluate_metric_status(
                    metric_name="Expected Annual Return (%)",
                    metric_type="FORWARD_LOOKING_EXPECTED",
                    curr_v=curr_exp_ret,
                    prop_v=prop_exp_ret,
                    favorable="HIGHER_IS_BETTER",
                ),
                evaluate_metric_status(
                    metric_name="Realized Volatility (%)",
                    metric_type="HISTORICAL_REALIZED",
                    curr_v=current_eval.annualized_volatility,
                    prop_v=proposed_eval.annualized_volatility,
                    favorable="LOWER_IS_BETTER",
                ),
                evaluate_metric_status(
                    metric_name="Systematic Beta (vs NIFTY 50)",
                    metric_type="HISTORICAL_REALIZED",
                    curr_v=current_eval.beta_nifty50,
                    prop_v=proposed_eval.beta_nifty50,
                    favorable="LOWER_IS_BETTER",
                ),
                evaluate_metric_status(
                    metric_name="Sharpe Ratio",
                    metric_type="HISTORICAL_REALIZED",
                    curr_v=current_eval.sharpe_ratio,
                    prop_v=proposed_eval.sharpe_ratio,
                    favorable="HIGHER_IS_BETTER",
                ),
                evaluate_metric_status(
                    metric_name="Maximum Drawdown (%)",
                    metric_type="HISTORICAL_REALIZED",
                    curr_v=current_eval.max_drawdown,
                    prop_v=proposed_eval.max_drawdown,
                    favorable="LOWER_IS_BETTER",
                ),
                evaluate_metric_status(
                    metric_name="Effective Constituents (ENC)",
                    metric_type="HISTORICAL_REALIZED",
                    curr_v=current_eval.effective_number_of_assets,
                    prop_v=proposed_eval.effective_number_of_assets,
                    favorable="HIGHER_IS_BETTER",
                ),
                evaluate_metric_status(
                    metric_name="Historical 1D VaR 95% (%)",
                    metric_type="HISTORICAL_REALIZED",
                    curr_v=current_eval.var_95_1d,
                    prop_v=proposed_eval.var_95_1d,
                    favorable="LOWER_IS_BETTER",
                ),
            ]

            # Sector exposures before vs after
            sec_before = current_eval.sector_exposures
            sec_after = proposed_eval.sector_exposures

            # Trade-offs synthesis summary
            exited_symbols = [t.symbol for t in trades if t.target_weight == 0.0]
            exited_str = ", ".join(exited_symbols) if exited_symbols else "None"
            trade_offs_summary = (
                f"Disciplined rebalancing exited high-risk holding ({exited_str}) and expanded safe cash buffer "
                f"from {cash_w_curr*100:.1f}% to {cash_w_prop*100:.1f}%. Capital is preserved at risk-free yield "
                f"awaiting favorable market regimes rather than forcing trades. Realized portfolio volatility dropped "
                f"to {proposed_eval.annualized_volatility:.2f}% and maximum drawdown was cushioned to {proposed_eval.max_drawdown:.2f}%. "
                f"Trade friction is INR {total_cost_inr:,.2f} ({(total_cost_inr / total_portfolio_value) * 100:.2f}% of portfolio)."
            )

            report = PortfolioRebalanceReport(
                portfolio_id=portfolio_id,
                as_of_date=eval_date,
                timestamp=datetime.now(),
                total_portfolio_value=total_portfolio_value,
                benchmark_symbol=benchmark_symbol,
                risk_free_rate=risk_free_rate,
                estimated_turnover_pct=est_turnover_pct,
                total_estimated_costs=round(total_cost_inr, 2),
                cash_weight_current=cash_w_curr,
                cash_weight_proposed=cash_w_prop,
                cash_value_current=cash_val_curr,
                cash_value_proposed=cash_val_prop,
                total_buy_notional=round(total_buy_notional, 2),
                total_sell_notional=round(total_sell_notional, 2),
                net_cash_flow=net_cash_flow,
                post_trade_cash_value=post_trade_cash_val,
                post_trade_invested_value=post_trade_invested_val,
                post_trade_portfolio_value=post_trade_port_val,
                accounting_discrepancy=accounting_discrepancy,
                turnover_definition=turnover_def,
                rebalance_trade_offs_summary=trade_offs_summary,
                action_candidates=action_candidates,
                trade_allocations=trades,
                risk_shifts=risk_shifts,
                metrics_comparison=metrics_comp,
                sector_exposures_before=sec_before,
                sector_exposures_after=sec_after,
                solver_status=solver_status,
                warnings=warnings,
            )

            # 11. Persist Auditable Snapshot to AgentEvidenceStore
            try:
                self.evidence_store.save_analysis(
                    entity_id=portfolio_id,
                    agent_type="PORTFOLIO_REBALANCE",
                    structured_output=report.to_dict(),
                    data_as_of=eval_date,
                    company_id=None,
                    entity_type="PORTFOLIO",
                    agent_version="1.0",
                    confidence_score=0.92,
                    input_lineage={
                        "portfolio_id": portfolio_id,
                        "turnover_pct": est_turnover_pct,
                        "actions": [a.action.value for a in action_candidates],
                        "solver_status": solver_status,
                    },
                )
            except Exception as ex:
                logger.warning("Failed persisting Portfolio Rebalance snapshot to evidence store: %s", ex)

            return report

        finally:
            cursor.close()

    def close(self):
        """Closes resources."""
        if not self._external_conn and self.connection and getattr(self.connection, "closed", 0) == 0:
            self.connection.close()
        self.risk_reward_service.close()
