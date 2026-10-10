"""
Orchestration Schema Definitions

Defines types, enums, execution steps, and structured results for the
system-wide multi-agent orchestration layer.
"""

from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from enum import Enum
from typing import Dict, Any, List, Optional
import uuid


class WorkflowType(str, Enum):
    COMPANY_ANALYSIS = "COMPANY_ANALYSIS"
    PORTFOLIO_CONSTRUCTION = "PORTFOLIO_CONSTRUCTION"
    PORTFOLIO_EVALUATION = "PORTFOLIO_EVALUATION"
    PORTFOLIO_REBALANCE = "PORTFOLIO_REBALANCE"


class WorkflowStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    FAILED = "FAILED"


@dataclass
class ExecutionStep:
    """Tracks an individual agent or service execution step within a workflow."""
    agent_name: str
    status: str                         # 'COMPLETED', 'CACHED', 'FAILED', 'SKIPPED'
    duration_seconds: float = 0.0
    cache_hit: bool = False
    details: Optional[str] = None
    error: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class WorkflowResult:
    """Canonical structured response returned by all orchestration workflows."""
    run_id: str
    workflow_type: str
    status: str
    as_of_date: Optional[str] = None
    entity_id: Optional[str] = None
    duration_seconds: float = 0.0
    execution_lineage: List[Dict[str, Any]] = field(default_factory=list)
    data: Optional[Dict[str, Any]] = None
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
