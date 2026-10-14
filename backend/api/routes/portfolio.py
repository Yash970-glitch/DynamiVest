"""
Portfolio Management API Endpoints
"""

from fastapi import APIRouter, Depends, HTTPException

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
