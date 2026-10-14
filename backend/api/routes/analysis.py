"""
Company Multi-Agent Analysis API Endpoints
"""

from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.orchestrator.service import OrchestrationService
from backend.api.deps import get_orchestrator
from backend.api.schemas import CompanyAnalysisRequest, APIResponseEnvelope

router = APIRouter(prefix="/analysis", tags=["Security Analysis"])


@router.post("/company", response_model=APIResponseEnvelope, summary="Run Complete Multi-Agent Analysis")
def analyze_company(request: CompanyAnalysisRequest, orchestrator: OrchestrationService = Depends(get_orchestrator)):
    """
    Triggers complete multi-agent analysis for a company:
    - Checks evidence cache before running compute.
    - Concurrently runs missing specialist agents (Fundamental, Technical, News, Market).
    - Synthesizes risk, return, and alpha metrics via Risk & Reward Agent.
    """
    result = orchestrator.analyze_company(
        symbol=request.symbol,
        as_of_date=request.as_of_date,
        force_refresh=request.force_refresh,
    )

    if result.status == "FAILED" and not result.data:
        raise HTTPException(
            status_code=400 if "Unknown company" in str(result.errors) else 500,
            detail={
                "message": "Company analysis failed",
                "errors": result.errors,
                "run_id": result.run_id,
            },
        )

    return APIResponseEnvelope(
        success=result.status in ["COMPLETED", "PARTIAL_SUCCESS"],
        status=result.status,
        message=f"Analysis for {result.entity_id} completed with status: {result.status}",
        run_id=result.run_id,
        as_of_date=result.as_of_date,
        duration_seconds=result.duration_seconds,
        execution_lineage=result.execution_lineage,
        data=result.data,
        warnings=result.warnings,
        errors=result.errors,
    )


@router.get("/company/{symbol}", response_model=APIResponseEnvelope, summary="Get Company Analysis by Ticker")
def get_company_analysis(
    symbol: str,
    as_of_date: Optional[date] = Query(None, description="Point-in-time date"),
    force_refresh: bool = Query(False, description="Force re-execution of agents"),
    orchestrator: OrchestrationService = Depends(get_orchestrator),
):
    """Convenience GET endpoint to analyze or retrieve analysis for a stock ticker."""
    result = orchestrator.analyze_company(
        symbol=symbol,
        as_of_date=as_of_date,
        force_refresh=force_refresh,
    )

    if result.status == "FAILED" and not result.data:
        raise HTTPException(
            status_code=404 if "Unknown company" in str(result.errors) else 500,
            detail={"errors": result.errors, "run_id": result.run_id},
        )

    return APIResponseEnvelope(
        success=result.status in ["COMPLETED", "PARTIAL_SUCCESS"],
        status=result.status,
        message=f"Analysis for {result.entity_id} completed",
        run_id=result.run_id,
        as_of_date=result.as_of_date,
        duration_seconds=result.duration_seconds,
        execution_lineage=result.execution_lineage,
        data=result.data,
        warnings=result.warnings,
        errors=result.errors,
    )
