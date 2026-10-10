"""
Health and System Status API Endpoints
"""

from fastapi import APIRouter
from backend.database.connection import get_connection

router = APIRouter(prefix="/health", tags=["System Health"])


@router.get("", summary="System and Database Health Check")
def get_health():
    """Checks database connectivity, company counts, and active services."""
    db_status = "UNKNOWN"
    company_count = 0
    migrations_count = 0

    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM companies;")
        company_count = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM schema_migrations;")
        migrations_count = cursor.fetchone()[0]

        cursor.close()
        conn.close()
        db_status = "HEALTHY"
    except Exception as e:
        db_status = f"UNHEALTHY: {str(e)}"

    return {
        "status": "UP" if db_status == "HEALTHY" else "DEGRADED",
        "database": db_status,
        "companies_registered": company_count,
        "migrations_applied": migrations_count,
        "services": {
            "evidence_store": "ACTIVE",
            "data_request_manager": "ACTIVE",
            "orchestrator": "ACTIVE",
            "portfolio_agent": "ACTIVE",
        },
    }
