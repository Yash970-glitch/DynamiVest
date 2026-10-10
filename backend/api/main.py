"""
DynamiVest REST API Server - Main Application Entry Point
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes.health import router as health_router
from backend.api.routes.analysis import router as analysis_router
from backend.api.routes.portfolio import router as portfolio_router
from backend.api.routes.runs import router as runs_router

app = FastAPI(
    title="DynamiVest AI Portfolio Management API",
    version="1.0.0",
    description=(
        "Institutional-grade AI portfolio construction, evaluation, risk analysis, "
        "and risk-driven rebalancing system for Indian equities."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
)

# Enable Cross-Origin Resource Sharing (CORS) for frontend clients
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API v1 Routers
app.include_router(health_router, prefix="/api/v1")
app.include_router(analysis_router, prefix="/api/v1")
app.include_router(portfolio_router, prefix="/api/v1")
app.include_router(runs_router, prefix="/api/v1")


@app.get("/", tags=["Root"])
def root():
    """System information root endpoint."""
    return {
        "service": "DynamiVest API",
        "version": "1.0.0",
        "status": "ONLINE",
        "documentation": "/docs",
        "health": "/api/v1/health",
    }
