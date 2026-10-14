"""
FastAPI dependencies.

Each request gets its own OrchestrationService and therefore its own Postgres
connection, which is closed when the response is sent. Previously the service
was constructed inline and its connection was never released.
"""

from typing import Iterator

from backend.orchestrator.service import OrchestrationService


def get_orchestrator() -> Iterator[OrchestrationService]:
    service = OrchestrationService()
    try:
        yield service
    finally:
        service.close()
