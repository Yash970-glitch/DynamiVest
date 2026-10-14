"""
Insight endpoints used by the web UI: company search, prices, the research
report, technical forecast, multi-source news, event study, model validation,
background analysis jobs and the cited LLM explainer.
"""

import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.agents.common.evidence_store import AgentEvidenceStore
from backend.agents.common.symbol_resolver import resolve_company
from backend.database.connection import get_connection

router = APIRouter(tags=["Insights"])
ROOT = Path(__file__).resolve().parents[3]


def _clean(obj: Any) -> Any:
    """JSON-safe copy (numpy scalars, dates, NaN)."""
    def default(o):
        if hasattr(o, "item"):
            return o.item()
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        if hasattr(o, "to_dict"):
            return o.to_dict()
        return str(o)
    return json.loads(json.dumps(obj, default=default).replace("NaN", "null"))


def _resolve(conn, symbol: str):
    r = resolve_company(conn, symbol)
    if r is None:
        raise HTTPException(status_code=404, detail=f"Unknown company '{symbol}'")
    return r


# ---------------------------------------------------------------------------
# reference data
# ---------------------------------------------------------------------------

@router.get("/companies", summary="Search companies")
def search_companies(q: str = Query("", description="Symbol or name fragment"), limit: int = 20):
    conn = get_connection()
    try:
        cur = conn.cursor()
        like = f"%{q.strip().upper()}%"
        cur.execute(
            """
            SELECT c.symbol, c.company_name, s.sector_name
            FROM companies c LEFT JOIN sectors s ON s.sector_id = c.sector_id
            WHERE UPPER(c.symbol) LIKE %s OR UPPER(c.company_name) LIKE %s
            ORDER BY (UPPER(c.symbol) = %s) DESC, (UPPER(c.symbol) LIKE %s) DESC, c.symbol
            LIMIT %s
            """,
            (like, like, q.strip().upper(), f"{q.strip().upper()}%", limit),
        )
        return [{"symbol": r[0], "name": r[1], "sector": r[2]} for r in cur.fetchall()]
    finally:
        conn.close()


@router.get("/prices/{symbol}", summary="Clean daily prices with NIFTY 50 for charts")
def prices(symbol: str, days: int = 750, as_of_date: Optional[date] = None):
    conn = get_connection()
    try:
        c = _resolve(conn, symbol)
        cur = conn.cursor()
        if as_of_date is None:
            cur.execute(
                "SELECT MAX((candle_datetime AT TIME ZONE 'Asia/Kolkata')::date) FROM price_history_clean WHERE company_id = %s",
                (c.company_id,),
            )
            end = cur.fetchone()[0] or date.today()
        else:
            end = as_of_date
        start = end - timedelta(days=int(days * 1.45))
        cur.execute(
            """
            SELECT (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date, open_price, high_price, low_price, close_price, volume
            FROM price_history_clean WHERE company_id = %s AND timeframe = '1d'
              AND (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date BETWEEN %s AND %s ORDER BY 1
            """,
            (c.company_id, start, end),
        )
        rows = cur.fetchall()
        cur.execute(
            """
            SELECT (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date, p.close_price
            FROM index_price_history p JOIN market_indexes i ON i.index_id = p.index_id
            WHERE i.index_symbol = 'NIF50' AND (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date BETWEEN %s AND %s ORDER BY 1
            """,
            (start, end),
        )
        idx = cur.fetchall()
        return _clean({
            "symbol": c.symbol, "name": c.company_name, "sector": c.sector_name,
            "candles": [{"d": r[0], "o": float(r[1]), "h": float(r[2]), "l": float(r[3]), "c": float(r[4]), "v": r[5]} for r in rows],
            "nifty50": [{"d": r[0], "c": float(r[1])} for r in idx],
        })
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# specialist outputs
# ---------------------------------------------------------------------------

def _latest_or_run(agent_type: str, symbol: str, as_of_date: Optional[date], runner, max_age_days: int = 3,
                   required_key: Optional[str] = None):
    store = AgentEvidenceStore()
    try:
        ev = store.get_latest_analysis(symbol, agent_type, max_age_days=max_age_days, as_of_date=as_of_date)
        if ev is not None and required_key and not ev["structured_output"].get(required_key):
            ev = None  # snapshot from an older agent version
        if ev is None:
            runner()
            ev = store.get_latest_analysis(symbol, agent_type, as_of_date=as_of_date)
        if ev is None:
            raise HTTPException(status_code=422, detail=f"{agent_type} analysis unavailable for {symbol}")
        return _clean({"analysis_id": ev["analysis_id"], "data_as_of": ev["data_as_of"],
                       "analysis_timestamp": ev["analysis_timestamp"], "output": ev["structured_output"]})
    finally:
        store.close()


@router.get("/fundamental/{symbol}", summary="Research-analyst fundamental report")
def fundamental(symbol: str, as_of_date: Optional[date] = None, refresh: bool = False):
    from backend.agents.fundamental.agent import FundamentalAnalysisAgent

    conn = get_connection()
    try:
        c = _resolve(conn, symbol)
    finally:
        conn.close()
    run = lambda: FundamentalAnalysisAgent().analyze(c.symbol, as_of_date=as_of_date)
    if refresh:
        run()
    return _latest_or_run("FUNDAMENTAL", c.symbol, as_of_date, run, required_key="research_report")


@router.get("/technical/{symbol}", summary="Technical state and validated forecast")
def technical(symbol: str, as_of_date: Optional[date] = None, refresh: bool = False):
    from backend.agents.technical.agent import TechnicalAnalysisAgent

    conn = get_connection()
    try:
        c = _resolve(conn, symbol)
    finally:
        conn.close()
    run = lambda: TechnicalAnalysisAgent().analyze(c.symbol, as_of_date=as_of_date)
    if refresh:
        run()
    return _latest_or_run("TECHNICAL", c.symbol, as_of_date, run, max_age_days=1, required_key="price_forecast")


@router.get("/news/{symbol}", summary="Multi-source news, sentiment, event study and relative behaviour")
def news(symbol: str, as_of_date: Optional[date] = None, refresh: bool = False):
    from backend.agents.news.agent import NewsIntelligenceAgent

    conn = get_connection()
    try:
        c = _resolve(conn, symbol)
    finally:
        conn.close()
    run = lambda: NewsIntelligenceAgent().get_company_hub_state(c.symbol, as_of_date=as_of_date, refresh=True)
    if refresh:
        run()
    return _latest_or_run("NEWS", c.symbol, as_of_date, run, max_age_days=1, required_key="multi_source_sentiment")


@router.get("/market", summary="Market regime and sector rotation")
def market(as_of_date: Optional[date] = None):
    from backend.agents.market_sentiment.agent import MarketSentimentAgent

    store = AgentEvidenceStore()
    try:
        ev = store.get_latest_analysis("MARKET", "MARKET_INTELLIGENCE", entity_type="MARKET", max_age_days=1, as_of_date=as_of_date)
        if ev is None:
            MarketSentimentAgent().run_analysis(as_of_date=as_of_date)
            ev = store.get_latest_analysis("MARKET", "MARKET_INTELLIGENCE", entity_type="MARKET", as_of_date=as_of_date)
        return _clean({"analysis_id": ev["analysis_id"], "data_as_of": ev["data_as_of"], "output": ev["structured_output"]})
    finally:
        store.close()


@router.get("/models/technical", summary="Walk-forward validation report of the technical model")
def technical_model_report():
    p = ROOT / "models" / "technical" / "report.json"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Model not trained. Run scripts/train_technical_model.py")
    return json.loads(p.read_text())


@router.get("/news-event-study", summary="Universe-wide price reaction to news")
def event_study(as_of_date: Optional[date] = None):
    from backend.agents.news.event_study_runner import study_report

    conn = get_connection()
    try:
        return _clean(study_report(conn, as_of=as_of_date))
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# background analysis jobs
# ---------------------------------------------------------------------------

_EXEC = ThreadPoolExecutor(max_workers=2)
_JOBS: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()


class AnalysisJobRequest(BaseModel):
    symbol: str
    as_of_date: Optional[date] = None
    force_refresh: bool = False
    explain: bool = True


def _run_job(job_id: str, req: AnalysisJobRequest):
    from backend.agents.explainer.agent import ExplainerAgent
    from backend.orchestrator.service import OrchestrationService

    def step(msg):
        with _LOCK:
            _JOBS[job_id]["steps"].append({"t": datetime.now().isoformat(timespec="seconds"), "msg": msg})

    try:
        step("Running specialist agents and Risk & Reward synthesis")
        with OrchestrationService() as o:
            res = o.analyze_company(req.symbol, as_of_date=req.as_of_date, force_refresh=req.force_refresh)
        out = {"run": _clean(res.to_dict() if hasattr(res, "to_dict") else res.__dict__)}
        if res.data and req.explain:
            step("Writing cited explanation with the local LLM")
            store = AgentEvidenceStore()
            rr = store.get_latest_analysis(res.entity_id, "RISK_REWARD", as_of_date=req.as_of_date)
            store.close()
            ex = ExplainerAgent()
            exp = ex.explain(res.data, rr_analysis_id=rr["analysis_id"] if rr else None, as_of=req.as_of_date)
            ex.save(exp, company_id=res.data.get("company_id"), pit_as_of=req.as_of_date)
            out["explanation"] = _clean(exp.to_dict())
        with _LOCK:
            _JOBS[job_id].update(status="done", result=out)
        step("Done")
    except Exception as ex:
        with _LOCK:
            _JOBS[job_id].update(status="failed", error=str(ex))


@router.post("/jobs/analysis", summary="Start a full analysis (and explanation) in the background")
def start_analysis(req: AnalysisJobRequest):
    job_id = uuid.uuid4().hex[:12]
    with _LOCK:
        _JOBS[job_id] = {"job_id": job_id, "status": "running", "symbol": req.symbol.upper(),
                         "as_of_date": str(req.as_of_date) if req.as_of_date else None,
                         "started_at": datetime.now().isoformat(timespec="seconds"), "steps": []}
    _EXEC.submit(_run_job, job_id, req)
    return {"job_id": job_id, "status": "running"}


@router.get("/jobs/{job_id}", summary="Poll a background job")
def get_job(job_id: str):
    with _LOCK:
        job = _JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Unknown job")
        return dict(job)


# ---------------------------------------------------------------------------
# explainer
# ---------------------------------------------------------------------------

class ExplainRequest(BaseModel):
    symbol: str
    as_of_date: Optional[date] = None
    question: Optional[str] = Field(None, max_length=500)
    use_llm: bool = True


@router.post("/explain", summary="Cited explanation of the latest analysis (local LLM)")
def explain(req: ExplainRequest):
    from backend.agents.explainer.agent import ExplainerAgent
    from backend.orchestrator.service import OrchestrationService

    store = AgentEvidenceStore()
    try:
        conn = get_connection()
        try:
            c = _resolve(conn, req.symbol)
        finally:
            conn.close()
        rr = store.get_latest_analysis(c.symbol, "RISK_REWARD", max_age_days=3, as_of_date=req.as_of_date)
        if rr is None:
            with OrchestrationService() as o:
                o.analyze_company(c.symbol, as_of_date=req.as_of_date)
            rr = store.get_latest_analysis(c.symbol, "RISK_REWARD", as_of_date=req.as_of_date)
        if rr is None:
            raise HTTPException(status_code=422, detail="No analysis available to explain")
        ex = ExplainerAgent()
        exp = ex.explain(rr["structured_output"], rr_analysis_id=rr["analysis_id"], question=req.question,
                         as_of=req.as_of_date, use_llm=req.use_llm)
        exp_id = ex.save(exp, company_id=c.company_id, pit_as_of=req.as_of_date)
        return _clean({"explanation_id": exp_id, "risk_reward_analysis_id": rr["analysis_id"], **exp.to_dict()})
    finally:
        store.close()
