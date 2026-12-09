"""
DynamiVest REST API Server - Main Application Entry Point
"""

import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from backend.api.routes.health import router as health_router
from backend.api.routes.analysis import router as analysis_router
from backend.api.routes.portfolio import router as portfolio_router
from backend.api.routes.runs import router as runs_router
from backend.api.routes.insights import router as insights_router
from backend.api.routes.dashboard import router as dashboard_router, start_feed_refresher
from backend.api.routes.fundamentals import router as fundamentals_router
from backend.api.routes.technicals import router as technicals_router
from backend.api.routes.news_hub import router as news_hub_router
from backend.api.routes.market_hub import router as market_hub_router
from backend.api.routes.risk_reward_hub import router as risk_reward_hub_router
from backend.api.routes.screener import router as screener_router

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

# CORS: the API is meant to run locally, so only local front-ends may call it.
# Extra origins can be added with DYNAMIVEST_CORS_ORIGINS (comma separated).
_default_origins = [
    "http://localhost:8000", "http://127.0.0.1:8000",
    "http://localhost:5173", "http://127.0.0.1:5173",
    "http://localhost:3000", "http://127.0.0.1:3000",
]
_extra_origins = [o.strip() for o in os.getenv("DYNAMIVEST_CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_default_origins + _extra_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)

# Optional shared-secret auth. When DYNAMIVEST_API_KEY is set, every /api/v1
# request except the health check must send it in the X-API-Key header.
_API_KEY = os.getenv("DYNAMIVEST_API_KEY")


@app.middleware("http")
async def _api_key_guard(request: Request, call_next):
    path = request.url.path
    if _API_KEY and path.startswith("/api/v1") and not path.startswith("/api/v1/health"):
        if request.headers.get("X-API-Key") != _API_KEY:
            return JSONResponse(status_code=401, content={"detail": "Missing or invalid X-API-Key"})
    return await call_next(request)

@app.middleware("http")
async def _ui_revalidate(request: Request, call_next):
    # The web app is plain ES modules; make browsers revalidate them so edits show up on reload.
    response = await call_next(request)
    if request.url.path.startswith("/ui"):
        response.headers["Cache-Control"] = "no-cache"
    return response

# Mount API v1 Routers
app.include_router(health_router, prefix="/api/v1")
app.include_router(analysis_router, prefix="/api/v1")
app.include_router(portfolio_router, prefix="/api/v1")
app.include_router(runs_router, prefix="/api/v1")
app.include_router(insights_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(fundamentals_router, prefix="/api/v1")
app.include_router(technicals_router, prefix="/api/v1")
app.include_router(news_hub_router, prefix="/api/v1")
app.include_router(market_hub_router, prefix="/api/v1")
app.include_router(risk_reward_hub_router, prefix="/api/v1")
app.include_router(screener_router, prefix="/api/v1")


@app.on_event("startup")
def _start_news_refresher():
    # Pull the Economic Times / Moneycontrol RSS feeds in the background so the
    # home page news column fills while the server runs. Turn off with
    # DYNAMIVEST_NEWS_AUTOREFRESH=0 or from the app's Settings page.
    enabled = os.getenv("DYNAMIVEST_NEWS_AUTOREFRESH", "1") not in ("0", "false", "no")
    start_feed_refresher(enabled, int(os.getenv("DYNAMIVEST_NEWS_REFRESH_MINUTES", "10")))


@app.on_event("startup")
def _warm_technical_scan():
    # The scanner's setup history covers every stored feature row; build it once in the background.
    import threading
    from backend.api.routes.technicals import _frame
    from backend.api.routes.screener import _universe

    threading.Thread(target=lambda: _frame(), name="technical-scan-warmup", daemon=True).start()
    threading.Thread(target=lambda: _universe(), name="screener-universe-warmup", daemon=True).start()


@app.get("/", tags=["Root"])
def root():
    """System information root endpoint."""
    return {
        "service": "DynamiVest API",
        "version": "1.0.0",
        "status": "ONLINE",
        "documentation": "/docs",
        "ui": "/ui/",
        "health": "/api/v1/health",
    }


# Web UI (static, no build step)
_UI_DIR = Path(__file__).resolve().parents[2] / "frontend"
if _UI_DIR.exists():
    app.mount("/ui", StaticFiles(directory=str(_UI_DIR), html=True), name="ui")

    @app.get("/app", include_in_schema=False)
    def _ui_redirect():
        return RedirectResponse(url="/ui/")
