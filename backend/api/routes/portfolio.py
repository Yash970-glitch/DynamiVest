"""
Portfolio Management API Endpoints
"""

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.api.routes.insights import _clean
from backend.database.connection import get_connection
from backend.orchestrator.service import OrchestrationService
from backend.api.deps import get_orchestrator
from backend.api.schemas import (
    PortfolioConstructRequest,
    PortfolioEvaluateRequest,
    PortfolioRebalanceRequest,
    APIResponseEnvelope,
)

router = APIRouter(prefix="/portfolio", tags=["Portfolio Management"])


@router.post("/construct", response_model=APIResponseEnvelope, summary="Construct Optimal Portfolio")
def construct_portfolio(request: PortfolioConstructRequest, orchestrator: OrchestrationService = Depends(get_orchestrator)):
    """
    Constructs an optimal portfolio from client capital and candidate universe.
    - User-specified capital with exact rupee allocations.
    - SLSQP optimizer under strict diversification and cash buffer constraints.
    """
    constraints_dict = {
        "min_weight": request.min_weight,
        "max_weight": request.max_weight,
        "max_sector_weight": request.max_sector_weight,
        "cash_buffer_weight": request.cash_buffer_weight,
    }

    result = orchestrator.construct_portfolio(
        candidate_symbols=request.candidate_symbols,
        total_capital=request.total_capital,
        objective=request.objective,
        constraints=constraints_dict,
        as_of_date=request.as_of_date,
    )

    if result.status == "FAILED":
        raise HTTPException(
            status_code=400,
            detail={"message": "Portfolio construction failed", "errors": result.errors},
        )

    return APIResponseEnvelope(
        success=True,
        status=result.status,
        message="Portfolio constructed successfully",
        run_id=result.run_id,
        as_of_date=result.as_of_date,
        duration_seconds=result.duration_seconds,
        execution_lineage=result.execution_lineage,
        data=result.data,
        warnings=result.warnings,
        errors=result.errors,
    )


@router.post("/evaluate", response_model=APIResponseEnvelope, summary="Evaluate Existing Portfolio")
def evaluate_portfolio(request: PortfolioEvaluateRequest, orchestrator: OrchestrationService = Depends(get_orchestrator)):
    """
    Evaluates historical performance, risk attribution (PCR), and tail risk (VaR/CVaR)
    for a custom portfolio of holdings.
    """
    result = orchestrator.evaluate_portfolio(
        holdings=request.holdings,
        total_capital=request.total_capital,
        as_of_date=request.as_of_date,
        benchmark_symbol=request.benchmark_symbol,
    )

    if result.status == "FAILED":
        raise HTTPException(
            status_code=400,
            detail={"message": "Portfolio evaluation failed", "errors": result.errors},
        )

    return APIResponseEnvelope(
        success=True,
        status=result.status,
        message="Portfolio evaluated successfully",
        run_id=result.run_id,
        as_of_date=result.as_of_date,
        duration_seconds=result.duration_seconds,
        execution_lineage=result.execution_lineage,
        data=result.data,
        warnings=result.warnings,
        errors=result.errors,
    )


@router.post("/rebalance", response_model=APIResponseEnvelope, summary="Risk-Driven Portfolio Rebalance")
def rebalance_portfolio(request: PortfolioRebalanceRequest, orchestrator: OrchestrationService = Depends(get_orchestrator)):
    """
    Executes risk-driven portfolio rebalancing:
    - Detects risk changes across holdings.
    - Applies fiduciary rules: Maintains healthy assets, de-risks critical assets into cash.
    - Generates reconciled trade orders with exact rupee accounting (zero residual discrepancy).
    """
    constraints_dict = {
        "min_weight": request.min_weight,
        "max_weight": request.max_weight,
        "max_sector_weight": request.max_sector_weight,
        "cash_buffer_weight": request.cash_buffer_weight,
    }

    result = orchestrator.rebalance_portfolio(
        holdings=request.holdings,
        total_portfolio_value=request.total_portfolio_value,
        constraints=constraints_dict,
        candidate_universe=request.candidate_universe,
        as_of_date=request.as_of_date,
    )

    if result.status == "FAILED":
        raise HTTPException(
            status_code=400,
            detail={"message": "Portfolio rebalancing failed", "errors": result.errors},
        )

    return APIResponseEnvelope(
        success=True,
        status=result.status,
        message="Portfolio rebalanced successfully",
        run_id=result.run_id,
        as_of_date=result.as_of_date,
        duration_seconds=result.duration_seconds,
        execution_lineage=result.execution_lineage,
        data=result.data,
        warnings=result.warnings,
        errors=result.errors,
    )


@router.get("/stored", summary="Stored Portfolio Construction, Evaluation, and Rebalance analyses")
def get_stored_portfolios(limit: int = Query(30, ge=5, le=100)):
    conn = get_connection()
    try:
        cur = conn.cursor()
        latest: dict = {}
        for agent_type, key in (
            ("PORTFOLIO_CONSTRUCTION", "construction"),
            ("PORTFOLIO_EVALUATION", "evaluation"),
            ("PORTFOLIO_REBALANCE", "rebalance"),
        ):
            cur.execute(
                """
                SELECT analysis_id, entity_id, data_as_of, analysis_timestamp, structured_output
                FROM agent_analyses
                WHERE agent_type = %s AND status = 'COMPLETED'
                ORDER BY data_as_of DESC, analysis_timestamp DESC
                LIMIT 1
                """,
                (agent_type,),
            )
            r = cur.fetchone()
            latest[key] = (
                {
                    "analysis_id": r[0],
                    "entity_id": r[1],
                    "data_as_of": r[2],
                    "analysis_timestamp": r[3],
                    "output": r[4],
                }
                if r
                else None
            )

        cur.execute(
            """
            SELECT analysis_id, agent_type, entity_id, data_as_of, analysis_timestamp,
                   structured_output->>'objective' AS objective,
                   (structured_output->>'expected_annual_return')::float AS exp_ret,
                   (structured_output->>'expected_annual_volatility')::float AS exp_vol,
                   (structured_output->>'expected_sharpe_ratio')::float AS exp_sharpe,
                   (structured_output->>'cagr_annual_return')::float AS cagr,
                   (structured_output->>'sharpe_ratio')::float AS sharpe,
                   structured_output->>'solver_status' AS solver_status,
                   (structured_output->>'estimated_turnover_pct')::float AS turnover_pct,
                   (structured_output->>'total_portfolio_value')::float AS total_value
            FROM agent_analyses
            WHERE agent_type IN ('PORTFOLIO_CONSTRUCTION', 'PORTFOLIO_EVALUATION', 'PORTFOLIO_REBALANCE')
              AND status = 'COMPLETED'
            ORDER BY analysis_timestamp DESC
            LIMIT %s
            """,
            (limit,),
        )
        history = [
            {
                "analysis_id": r[0],
                "agent_type": r[1],
                "entity_id": r[2],
                "data_as_of": r[3],
                "analysis_timestamp": r[4],
                "objective": r[5],
                "expected_annual_return": r[6],
                "expected_annual_volatility": r[7],
                "expected_sharpe_ratio": r[8],
                "cagr_annual_return": r[9],
                "sharpe_ratio": r[10],
                "solver_status": r[11],
                "estimated_turnover_pct": r[12],
                "total_portfolio_value": r[13],
            }
            for r in cur.fetchall()
        ]

        # Also return latest RBI risk-free rate for default context
        cur.execute("SELECT yield_date, yield_percent FROM risk_free_rates ORDER BY yield_date DESC LIMIT 1")
        rfr = cur.fetchone()

        return _clean({
            "latest": latest,
            "history": history,
            "risk_free_rate": {"date": rfr[0], "rate_pct": float(rfr[1])} if rfr else None,
        })
    finally:
        conn.close()


@router.get("/stored/{analysis_id}", summary="Fetch a specific stored portfolio analysis by ID")
def get_stored_portfolio_by_id(analysis_id: int):
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT analysis_id, agent_type, entity_id, data_as_of, analysis_timestamp, structured_output
            FROM agent_analyses
            WHERE analysis_id = %s
              AND agent_type IN ('PORTFOLIO_CONSTRUCTION', 'PORTFOLIO_EVALUATION', 'PORTFOLIO_REBALANCE')
            """,
            (analysis_id,),
        )
        r = cur.fetchone()
        if r is None:
            raise HTTPException(status_code=404, detail=f"Portfolio analysis #{analysis_id} not found")
        return _clean({
            "analysis_id": r[0],
            "agent_type": r[1],
            "entity_id": r[2],
            "data_as_of": r[3],
            "analysis_timestamp": r[4],
            "output": r[5],
        })
    finally:
        conn.close()
