"""
DynamiVest Central Orchestrator Service

Orchestrates multi-agent execution workflows:
1. Complete Single-Company Analysis (Fundamental, Technical, News, Market Intelligence -> Risk & Reward)
2. Portfolio Construction from Investor Inputs
3. Portfolio Historical & Tail-Risk Evaluation
4. Risk-Driven Portfolio Rebalancing & Trade Reconciliation

Key Capabilities:
- Evidence Store reuse before invoking compute or external scrapers.
- Concurrency for independent specialist agents with thread-safe connections.
- Strict point-in-time enforcement (as_of_date).
- Fiduciary guardrails (cash buffer de-risking, no forced churn, user-specified capital).
- Auditable workflow runs persisted in orchestration_runs table.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
import json
import logging
import time
from typing import Dict, Any, List, Optional
import uuid

import numpy as np
import pandas as pd

from backend.database.connection import get_connection
from backend.agents.common.evidence_store import AgentEvidenceStore
from backend.agents.common.freshness_policy import DEFAULT_FRESHNESS_POLICIES
from backend.agents.common.data_request_manager import DataRequestManager
from backend.agents.common.symbol_resolver import resolve_company
from backend.agents.fundamental.agent import FundamentalAnalysisAgent
from backend.agents.technical.agent import TechnicalAnalysisAgent
from backend.agents.news.service import NewsIntelligenceService
from backend.agents.market_sentiment.agent import MarketSentimentAgent
from backend.agents.risk_reward.agent import RiskRewardAgent
from backend.agents.portfolio.agent import PortfolioAgent
from backend.agents.portfolio.schema import PortfolioConstraints
from backend.orchestrator.schema import (
    WorkflowType,
    WorkflowStatus,
    ExecutionStep,
    WorkflowResult,
)

logger = logging.getLogger(__name__)


def _serialize_for_db(obj: Any) -> Any:
    """Helper serializer for objects containing dates, Decimals, or NumPy types."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, (np.floating, float)):
        return float(obj)
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    if isinstance(obj, dict):
        return {k: _serialize_for_db(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_serialize_for_db(x) for x in obj]
    if hasattr(obj, "to_dict"):
        return _serialize_for_db(obj.to_dict())
    return str(obj) if obj is not None else None


class OrchestrationService:
    """Central orchestration engine coordinating specialist agents and portfolio workflows."""

    def __init__(self, connection=None, max_workers: int = 4):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()
        self.max_workers = max_workers
        self.evidence_store = AgentEvidenceStore(connection=self.connection)
        self.request_manager = DataRequestManager(connection=self.connection)
        self.portfolio_agent = PortfolioAgent(connection=self.connection)

    def _ensure_connection(self):
        if self.connection is None or getattr(self.connection, "closed", 0) != 0:
            self.connection = get_connection()
            self.evidence_store = AgentEvidenceStore(connection=self.connection)
            self.request_manager = DataRequestManager(connection=self.connection)
            self.portfolio_agent = PortfolioAgent(connection=self.connection)

    def close(self):
        """Release the database connection unless it was supplied by the caller."""
        if not self._external_conn and self.connection is not None:
            try:
                self.connection.close()
            except Exception:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _record_run_start(
        self,
        run_id: str,
        workflow_type: str,
        entity_id: Optional[str],
        as_of_date: Optional[date],
        parameters: Dict[str, Any],
    ):
        """Persists initial orchestration run record."""
        self._ensure_connection()
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                INSERT INTO orchestration_runs (
                    run_id, workflow_type, status, as_of_date, entity_id, parameters, started_at
                ) VALUES (%s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP);
                """,
                (
                    run_id,
                    workflow_type,
                    WorkflowStatus.RUNNING.value,
                    as_of_date,
                    entity_id,
                    json.dumps(_serialize_for_db(parameters)),
                ),
            )
            self.connection.commit()
        except Exception as e:
            logger.warning("Failed to record orchestration run start: %s", e)
            self.connection.rollback()
        finally:
            cursor.close()

    def _record_run_finish(
        self,
        run_id: str,
        status: str,
        duration_seconds: float,
        results: Optional[Dict[str, Any]],
        lineage: List[Dict[str, Any]],
        error_message: Optional[str] = None,
    ):
        """Updates orchestration run record with results and execution lineage."""
        self._ensure_connection()
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                UPDATE orchestration_runs
                SET status = %s,
                    duration_seconds = %s,
                    results = %s,
                    execution_lineage = %s,
                    error_message = %s,
                    completed_at = CURRENT_TIMESTAMP
                WHERE run_id = %s;
                """,
                (
                    status,
                    duration_seconds,
                    json.dumps(_serialize_for_db(results)) if results else None,
                    json.dumps(_serialize_for_db(lineage)),
                    error_message,
                    run_id,
                ),
            )
            self.connection.commit()
        except Exception as e:
            logger.warning("Failed to record orchestration run finish: %s", e)
            self.connection.rollback()
        finally:
            cursor.close()

    # -------------------------------------------------------------------------
    # WORKFLOW 1: COMPLETE SINGLE-COMPANY ANALYSIS
    # -------------------------------------------------------------------------

    def analyze_company(
        self,
        symbol: str,
        as_of_date: Optional[date] = None,
        force_refresh: bool = False,
    ) -> WorkflowResult:
        """
        Coordinates full company analysis:
        1. Resolves canonical company metadata and checks data availability.
        2. Reuses existing fresh evidence from Evidence Store if available.
        3. Concurrently triggers missing specialist agents (Fundamental, Technical, News, Market).
        4. Synthesizes inputs via RiskRewardAgent.
        """
        start_time = time.time()
        run_id = str(uuid.uuid4())
        clean_symbol = symbol.strip().upper()
        lineage: List[ExecutionStep] = []
        warnings: List[str] = []
        errors: List[str] = []

        self._record_run_start(
            run_id=run_id,
            workflow_type=WorkflowType.COMPANY_ANALYSIS.value,
            entity_id=clean_symbol,
            as_of_date=as_of_date,
            parameters={"force_refresh": force_refresh},
        )

        try:
            self._ensure_connection()
            cursor = self.connection.cursor()

            # 1. Resolve Company Identifier
            resolved = resolve_company(self.connection, clean_symbol)
            if resolved is None:
                err_msg = f"Unknown company symbol: '{clean_symbol}'. Not found in database."
                errors.append(err_msg)
                duration = time.time() - start_time
                self._record_run_finish(run_id, WorkflowStatus.FAILED.value, duration, None, [s.to_dict() for s in lineage], err_msg)
                return WorkflowResult(
                    run_id=run_id,
                    workflow_type=WorkflowType.COMPANY_ANALYSIS.value,
                    status=WorkflowStatus.FAILED.value,
                    entity_id=clean_symbol,
                    as_of_date=as_of_date.isoformat() if as_of_date else None,
                    duration_seconds=round(duration, 3),
                    errors=errors,
                )

            company_id, canonical_symbol = resolved.company_id, resolved.symbol
            cursor.close()

            # 2. Check Data Availability in Feature Store / Price History
            cursor = self.connection.cursor()
            cursor.execute(
                "SELECT COUNT(*) FROM price_history WHERE company_id = %s AND timeframe = '1d';",
                (company_id,),
            )
            price_count = cursor.fetchone()[0]
            cursor.close()

            if price_count < 20:
                warnings.append(
                    f"Sparse price history for {canonical_symbol} ({price_count} bars). Triggering deduplicated data request."
                )
                self.request_manager.request_data(
                    requester_agent="ORCHESTRATOR",
                    entity_type="COMPANY",
                    entity_id=canonical_symbol,
                    dataset="price_history",
                    priority="HIGH",
                    reason="Orchestrator required minimum price bars for analysis",
                )

            # 3. Check Evidence Store for existing specialist snapshots
            bundle = {}
            if not force_refresh:
                bundle = self.evidence_store.get_latest_bundle(
                    entity_id=canonical_symbol,
                    agents=["FUNDAMENTAL", "TECHNICAL", "NEWS", "MARKET_INTELLIGENCE"],
                    max_age_days=DEFAULT_FRESHNESS_POLICIES["agent_analyses"].max_staleness_calendar_days,
                    as_of_date=as_of_date,
                )

            # 4. Determine missing or stale specialists
            missing_agents: List[str] = []
            for agent_name in ["FUNDAMENTAL", "TECHNICAL", "NEWS", "MARKET_INTELLIGENCE"]:
                agent_evidence = bundle.get(agent_name)
                if agent_evidence is not None and not force_refresh:
                    lineage.append(
                        ExecutionStep(
                            agent_name=agent_name,
                            status="CACHED",
                            cache_hit=True,
                            details=f"Reused snapshot from {agent_evidence.get('data_as_of')}",
                        )
                    )
                else:
                    missing_agents.append(agent_name)

            # 5. Concurrently run missing specialists
            if missing_agents:
                def _run_single_agent(agent_name: str) -> ExecutionStep:
                    step_start = time.time()
                    conn_worker = None
                    try:
                        conn_worker = get_connection()
                        if agent_name == "FUNDAMENTAL":
                            f_agent = FundamentalAnalysisAgent(connection=conn_worker)
                            f_agent.analyze(symbol=canonical_symbol, as_of_date=as_of_date)
                        elif agent_name == "TECHNICAL":
                            t_agent = TechnicalAnalysisAgent(connection=conn_worker)
                            t_agent.analyze(symbol=canonical_symbol, as_of_date=as_of_date)
                        elif agent_name == "NEWS":
                            n_service = NewsIntelligenceService()
                            n_service.get_company_news(symbol=canonical_symbol, as_of_date=as_of_date)
                        elif agent_name == "MARKET_INTELLIGENCE":
                            m_agent = MarketSentimentAgent()
                            m_agent.run_analysis(as_of_date=as_of_date)

                        step_dur = time.time() - step_start
                        return ExecutionStep(
                            agent_name=agent_name,
                            status="COMPLETED",
                            duration_seconds=round(step_dur, 3),
                            cache_hit=False,
                        )
                    except Exception as ex:
                        step_dur = time.time() - step_start
                        logger.warning("Specialist agent %s execution failed: %s", agent_name, ex)
                        return ExecutionStep(
                            agent_name=agent_name,
                            status="FAILED",
                            duration_seconds=round(step_dur, 3),
                            error=str(ex),
                        )
                    finally:
                        if conn_worker:
                            try:
                                conn_worker.close()
                            except Exception:
                                pass

                with ThreadPoolExecutor(max_workers=min(self.max_workers, len(missing_agents))) as executor:
                    future_to_agent = {executor.submit(_run_single_agent, a): a for a in missing_agents}
                    for future in as_completed(future_to_agent):
                        step_result = future.result()
                        lineage.append(step_result)
                        if step_result.status == "FAILED":
                            warnings.append(f"Agent {step_result.agent_name} encountered an issue: {step_result.error}")

            # 6. Execute Risk & Reward Synthesis
            synth_start = time.time()
            rr_agent = RiskRewardAgent(connection=self.connection, auto_orchestrate=False)
            rr_report = rr_agent.analyze(symbol=canonical_symbol, as_of_date=as_of_date)
            synth_dur = time.time() - synth_start

            if rr_report:
                lineage.append(
                    ExecutionStep(
                        agent_name="RISK_REWARD",
                        status="COMPLETED",
                        duration_seconds=round(synth_dur, 3),
                        details=f"Classification: {getattr(rr_report, 'standalone_attractiveness', 'EVALUATED')}",
                    )
                )
                data_output = rr_report.to_dict()
                workflow_status = (
                    WorkflowStatus.PARTIAL_SUCCESS.value if any(s.status == "FAILED" for s in lineage)
                    else WorkflowStatus.COMPLETED.value
                )
            else:
                lineage.append(
                    ExecutionStep(
                        agent_name="RISK_REWARD",
                        status="FAILED",
                        duration_seconds=round(synth_dur, 3),
                        error="Synthesis could not produce report due to insufficient data.",
                    )
                )
                data_output = None
                workflow_status = WorkflowStatus.FAILED.value
                errors.append("Risk & Reward synthesis failed to produce an evaluation report.")

            duration = time.time() - start_time
            self._record_run_finish(
                run_id=run_id,
                status=workflow_status,
                duration_seconds=round(duration, 3),
                results=data_output,
                lineage=[s.to_dict() for s in lineage],
                error_message="; ".join(errors) if errors else None,
            )

            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.COMPANY_ANALYSIS.value,
                status=workflow_status,
                entity_id=canonical_symbol,
                as_of_date=as_of_date.isoformat() if as_of_date else None,
                duration_seconds=round(duration, 3),
                execution_lineage=[s.to_dict() for s in lineage],
                data=data_output,
                warnings=warnings,
                errors=errors,
            )

        except Exception as e:
            logger.error("Error during company analysis workflow: %s", e, exc_info=True)
            duration = time.time() - start_time
            errors.append(str(e))
            self._record_run_finish(run_id, WorkflowStatus.FAILED.value, duration, None, [s.to_dict() for s in lineage], str(e))
            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.COMPANY_ANALYSIS.value,
                status=WorkflowStatus.FAILED.value,
                entity_id=clean_symbol,
                as_of_date=as_of_date.isoformat() if as_of_date else None,
                duration_seconds=round(duration, 3),
                execution_lineage=[s.to_dict() for s in lineage],
                warnings=warnings,
                errors=errors,
            )

    # -------------------------------------------------------------------------
    # WORKFLOW 2: PORTFOLIO CONSTRUCTION
    # -------------------------------------------------------------------------

    def construct_portfolio(
        self,
        candidate_symbols: List[str],
        total_capital: float,
        objective: str = "MAX_SHARPE",
        constraints: Optional[Dict[str, Any]] = None,
        current_holdings: Optional[Dict[str, float]] = None,
        as_of_date: Optional[date] = None,
    ) -> WorkflowResult:
        """
        Coordinates portfolio construction under client risk constraints.
        - total_capital must be specified by the user.
        - Enforces strict fiduciary boundaries (min weight, max weight, cash reserve).
        - Generates exact rupee allocations without random figures.
        """
        start_time = time.time()
        run_id = str(uuid.uuid4())
        lineage: List[ExecutionStep] = []
        warnings: List[str] = []
        errors: List[str] = []

        if total_capital <= 0:
            err = "Total capital must be greater than zero."
            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.PORTFOLIO_CONSTRUCTION.value,
                status=WorkflowStatus.FAILED.value,
                duration_seconds=0.0,
                errors=[err],
            )

        self._record_run_start(
            run_id=run_id,
            workflow_type=WorkflowType.PORTFOLIO_CONSTRUCTION.value,
            entity_id=f"UNIVERSE_{len(candidate_symbols)}",
            as_of_date=as_of_date,
            parameters={
                "candidate_symbols": candidate_symbols,
                "total_capital": total_capital,
                "objective": objective,
                "constraints": constraints,
            },
        )

        try:
            # Build PortfolioConstraints object
            c_obj = PortfolioConstraints()
            if constraints:
                if "min_weight" in constraints:
                    c_obj.min_weight = float(constraints["min_weight"])
                if "max_weight" in constraints:
                    c_obj.max_weight = float(constraints["max_weight"])
                if "max_sector_weight" in constraints:
                    c_obj.max_sector_weight = float(constraints["max_sector_weight"])
                if "cash_buffer_weight" in constraints:
                    c_obj.target_cash_weight = float(constraints["cash_buffer_weight"])
                if "target_cash_weight" in constraints:
                    c_obj.target_cash_weight = float(constraints["target_cash_weight"])

            # Execute construction service
            step_start = time.time()
            report = self.portfolio_agent.construct(
                universe=candidate_symbols,
                objective=objective,
                constraints=c_obj,
                current_holdings=current_holdings,
                as_of_date=as_of_date,
            )
            step_dur = time.time() - step_start

            lineage.append(
                ExecutionStep(
                    agent_name="PORTFOLIO_CONSTRUCTION",
                    status="COMPLETED",
                    duration_seconds=round(step_dur, 3),
                    details=f"Objective: {objective}, Assets: {len(report.allocations)}",
                )
            )

            # Reconcile exact rupee values from user-specified capital
            report_dict = report.to_dict()
            allocations_with_values = []
            for alloc in report.allocations:
                val = round(alloc.target_weight * total_capital, 2)
                alloc_dict = alloc.to_dict()
                alloc_dict["allocated_value"] = val
                allocations_with_values.append(alloc_dict)

            cash_weight = getattr(report.constraints_applied, "target_cash_weight", 0.05)
            cash_val = round(cash_weight * total_capital, 2)
            report_dict["allocations"] = allocations_with_values
            report_dict["total_capital"] = total_capital
            report_dict["cash_weight"] = cash_weight
            report_dict["cash_value"] = cash_val

            duration = time.time() - start_time
            self._record_run_finish(
                run_id=run_id,
                status=WorkflowStatus.COMPLETED.value,
                duration_seconds=round(duration, 3),
                results=report_dict,
                lineage=[s.to_dict() for s in lineage],
            )

            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.PORTFOLIO_CONSTRUCTION.value,
                status=WorkflowStatus.COMPLETED.value,
                as_of_date=as_of_date.isoformat() if as_of_date else None,
                duration_seconds=round(duration, 3),
                execution_lineage=[s.to_dict() for s in lineage],
                data=report_dict,
                warnings=warnings,
                errors=errors,
            )

        except Exception as e:
            logger.error("Error in portfolio construction workflow: %s", e, exc_info=True)
            duration = time.time() - start_time
            errors.append(str(e))
            self._record_run_finish(run_id, WorkflowStatus.FAILED.value, duration, None, [s.to_dict() for s in lineage], str(e))
            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.PORTFOLIO_CONSTRUCTION.value,
                status=WorkflowStatus.FAILED.value,
                duration_seconds=round(duration, 3),
                execution_lineage=[s.to_dict() for s in lineage],
                errors=errors,
            )

    # -------------------------------------------------------------------------
    # WORKFLOW 3: PORTFOLIO EVALUATION
    # -------------------------------------------------------------------------

    def evaluate_portfolio(
        self,
        holdings: Dict[str, float],
        total_capital: Optional[float] = None,
        as_of_date: Optional[date] = None,
        benchmark_symbol: str = "NIFTY 50",
    ) -> WorkflowResult:
        """
        Coordinates historical and tail-risk evaluation of a client portfolio.
        Calculates CAGR, Volatility, Sharpe, Sortino, VaR/CVaR, and PCR risk attribution.
        """
        start_time = time.time()
        run_id = str(uuid.uuid4())
        lineage: List[ExecutionStep] = []
        warnings: List[str] = []
        errors: List[str] = []

        if not holdings:
            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.PORTFOLIO_EVALUATION.value,
                status=WorkflowStatus.FAILED.value,
                duration_seconds=0.0,
                errors=["Holdings dictionary cannot be empty."],
            )

        self._record_run_start(
            run_id=run_id,
            workflow_type=WorkflowType.PORTFOLIO_EVALUATION.value,
            entity_id=f"PORTFOLIO_{len(holdings)}",
            as_of_date=as_of_date,
            parameters={
                "holdings": holdings,
                "total_capital": total_capital,
                "benchmark_symbol": benchmark_symbol,
            },
        )

        try:
            step_start = time.time()
            report = self.portfolio_agent.evaluate(
                holdings=holdings,
                as_of_date=as_of_date,
                benchmark_symbol=benchmark_symbol,
            )
            step_dur = time.time() - step_start

            lineage.append(
                ExecutionStep(
                    agent_name="PORTFOLIO_EVALUATION",
                    status="COMPLETED",
                    duration_seconds=round(step_dur, 3),
                    details=f"Sharpe: {report.sharpe_ratio:.2f}, CAGR: {getattr(report, 'cagr_annual_return', 0.0):.2f}%",
                )
            )

            report_dict = report.to_dict()
            if total_capital:
                report_dict["total_capital"] = total_capital

            duration = time.time() - start_time
            self._record_run_finish(
                run_id=run_id,
                status=WorkflowStatus.COMPLETED.value,
                duration_seconds=round(duration, 3),
                results=report_dict,
                lineage=[s.to_dict() for s in lineage],
            )

            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.PORTFOLIO_EVALUATION.value,
                status=WorkflowStatus.COMPLETED.value,
                as_of_date=as_of_date.isoformat() if as_of_date else None,
                duration_seconds=round(duration, 3),
                execution_lineage=[s.to_dict() for s in lineage],
                data=report_dict,
                warnings=warnings,
                errors=errors,
            )

        except Exception as e:
            logger.error("Error in portfolio evaluation workflow: %s", e, exc_info=True)
            duration = time.time() - start_time
            errors.append(str(e))
            self._record_run_finish(run_id, WorkflowStatus.FAILED.value, duration, None, [s.to_dict() for s in lineage], str(e))
            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.PORTFOLIO_EVALUATION.value,
                status=WorkflowStatus.FAILED.value,
                duration_seconds=round(duration, 3),
                execution_lineage=[s.to_dict() for s in lineage],
                errors=errors,
            )

    # -------------------------------------------------------------------------
    # WORKFLOW 4: RISK-DRIVEN PORTFOLIO REBALANCING
    # -------------------------------------------------------------------------

    def rebalance_portfolio(
        self,
        holdings: Dict[str, float],
        total_portfolio_value: float,
        constraints: Optional[Dict[str, Any]] = None,
        candidate_universe: Optional[List[str]] = None,
        as_of_date: Optional[date] = None,
    ) -> WorkflowResult:
        """
        Coordinates risk-driven rebalancing:
        - Detects temporal risk changes per holding.
        - Enforces fiduciary rules: Maintain healthy holdings, de-risk to cash buffer.
        - Generates reconciled trade orders with exact rupee accounting (zero discrepancy).
        """
        start_time = time.time()
        run_id = str(uuid.uuid4())
        lineage: List[ExecutionStep] = []
        warnings: List[str] = []
        errors: List[str] = []

        if total_portfolio_value <= 0:
            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.PORTFOLIO_REBALANCE.value,
                status=WorkflowStatus.FAILED.value,
                duration_seconds=0.0,
                errors=["Total portfolio value must be greater than zero."],
            )

        self._record_run_start(
            run_id=run_id,
            workflow_type=WorkflowType.PORTFOLIO_REBALANCE.value,
            entity_id=f"REBALANCE_{len(holdings)}",
            as_of_date=as_of_date,
            parameters={
                "holdings": holdings,
                "total_portfolio_value": total_portfolio_value,
                "candidate_universe": candidate_universe,
            },
        )

        try:
            c_obj = PortfolioConstraints()
            if constraints:
                if "min_weight" in constraints:
                    c_obj.min_weight = float(constraints["min_weight"])
                if "max_weight" in constraints:
                    c_obj.max_weight = float(constraints["max_weight"])
                if "max_sector_weight" in constraints:
                    c_obj.max_sector_weight = float(constraints["max_sector_weight"])
                if "cash_buffer_weight" in constraints:
                    c_obj.target_cash_weight = float(constraints["cash_buffer_weight"])
                if "target_cash_weight" in constraints:
                    c_obj.target_cash_weight = float(constraints["target_cash_weight"])

            step_start = time.time()
            rebalance_report = self.portfolio_agent.rebalance(
                holdings=holdings,
                total_portfolio_value=total_portfolio_value,
                constraints=c_obj,
                candidate_universe=candidate_universe,
                as_of_date=as_of_date,
            )
            step_dur = time.time() - step_start

            lineage.append(
                ExecutionStep(
                    agent_name="PORTFOLIO_REBALANCE",
                    status="COMPLETED",
                    duration_seconds=round(step_dur, 3),
                    details=f"Reconciled discrepancy: {getattr(rebalance_report, 'accounting_discrepancy', 0.0):.2f}",
                )
            )

            report_dict = rebalance_report.to_dict()
            duration = time.time() - start_time
            self._record_run_finish(
                run_id=run_id,
                status=WorkflowStatus.COMPLETED.value,
                duration_seconds=round(duration, 3),
                results=report_dict,
                lineage=[s.to_dict() for s in lineage],
            )

            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.PORTFOLIO_REBALANCE.value,
                status=WorkflowStatus.COMPLETED.value,
                as_of_date=as_of_date.isoformat() if as_of_date else None,
                duration_seconds=round(duration, 3),
                execution_lineage=[s.to_dict() for s in lineage],
                data=report_dict,
                warnings=warnings,
                errors=errors,
            )

        except Exception as e:
            logger.error("Error in portfolio rebalancing workflow: %s", e, exc_info=True)
            duration = time.time() - start_time
            errors.append(str(e))
            self._record_run_finish(run_id, WorkflowStatus.FAILED.value, duration, None, [s.to_dict() for s in lineage], str(e))
            return WorkflowResult(
                run_id=run_id,
                workflow_type=WorkflowType.PORTFOLIO_REBALANCE.value,
                status=WorkflowStatus.FAILED.value,
                duration_seconds=round(duration, 3),
                execution_lineage=[s.to_dict() for s in lineage],
                errors=errors,
            )

    # -------------------------------------------------------------------------
    # WORKFLOW AUDIT LOOKUP
    # -------------------------------------------------------------------------

    def get_run(self, run_id: str) -> Optional[WorkflowResult]:
        """Retrieves past orchestration run by UUID."""
        self._ensure_connection()
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                """
                SELECT run_id, workflow_type, status, as_of_date, entity_id,
                       duration_seconds, execution_lineage, results, error_message, created_at
                FROM orchestration_runs
                WHERE run_id = %s;
                """,
                (run_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None

            r_id, wf_type, status, as_of, entity, dur, lineage_json, results_json, err, created = row
            return WorkflowResult(
                run_id=str(r_id),
                workflow_type=wf_type,
                status=status,
                as_of_date=as_of.isoformat() if as_of else None,
                entity_id=entity,
                duration_seconds=float(dur) if dur is not None else 0.0,
                execution_lineage=lineage_json if isinstance(lineage_json, list) else [],
                data=results_json if isinstance(results_json, dict) else None,
                errors=[err] if err else [],
                created_at=created.isoformat() if created else "",
            )
        finally:
            cursor.close()
