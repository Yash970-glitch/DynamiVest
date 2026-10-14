"""
Orchestration Runs and Audit API Endpoints
"""

from fastapi import APIRouter, Depends, HTTPException
from backend.orchestrator.service import OrchestrationService
from backend.api.deps import get_orchestrator
from backend.api.schemas import APIResponseEnvelope

router = APIRouter(prefix="/runs", tags=["Workflow Execution Runs"])


@router.get("/{run_id}", response_model=APIResponseEnvelope, summary="Get Workflow Run Status & Results")
def get_run_status(run_id: str, orchestrator: OrchestrationService = Depends(get_orchestrator)):
    """Retrieves an orchestration workflow run by UUID, including its lineage, timings, and results."""
    result = orchestrator.get_run(run_id=run_id)

    if not result:
        raise HTTPException(
            status_code=404,
            detail=f"Orchestration run '{run_id}' not found.",
        )

    return APIResponseEnvelope(
        success=result.status in ["COMPLETED", "PARTIAL_SUCCESS"],
        status=result.status,
        message=f"Run {result.run_id} ({result.workflow_type}) status: {result.status}",
        run_id=result.run_id,
        as_of_date=result.as_of_date,
        duration_seconds=result.duration_seconds,
        execution_lineage=result.execution_lineage,
        data=result.data,
        warnings=result.warnings,
        errors=result.errors,
    )
