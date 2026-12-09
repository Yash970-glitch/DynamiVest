"""
Risk & Reward workspace endpoints: universe risk-return matrix, RBI risk-free rate
reference series, per-company risk decomposition, CAPM hurdle, expected return
attribution, scenarios, tail risk, and historical Risk & Reward snapshots.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query

from backend.agents.common.symbol_resolver import resolve_company
from backend.api.routes.insights import _clean
from backend.database.connection import get_connection

router = APIRouter(prefix="/risk-reward", tags=["Risk & Reward Hub"])


@router.get("/overview", summary="Universe Risk & Reward matrix from stored analyses and RBI G-Sec rates")
def risk_reward_overview():
    conn = get_connection()
    try:
        cur = conn.cursor()

        cur.execute(
            """
            SELECT DISTINCT ON (a.entity_id)
                   a.entity_id, c.company_name, s.sector_name, a.data_as_of, a.analysis_timestamp,
                   a.structured_output
            FROM agent_analyses a
            LEFT JOIN companies c ON UPPER(c.symbol) = UPPER(a.entity_id)
            LEFT JOIN sectors s ON s.sector_id = c.sector_id
            WHERE a.agent_type = 'RISK_REWARD' AND a.status = 'COMPLETED'
            ORDER BY a.entity_id, a.data_as_of DESC, a.analysis_timestamp DESC
            """
        )
        rows: List[Dict[str, Any]] = []
        for sym, cname, sec, as_of, ts, out in cur.fetchall():
            out = out or {}
            rp = out.get("risk_profile") or {}
            hr = out.get("historical_risk") or {}
            rr = out.get("required_return") or {}
            er = out.get("expected_return") or {}
            al = out.get("alpha_assessment") or {}
            rm = out.get("risk_adjusted_metrics") or {}
            sa = out.get("signal_alignment") or {}
            rows.append({
                "symbol": sym,
                "company_name": out.get("company_name") or cname,
                "sector": out.get("sector_name") or sec,
                "data_as_of": out.get("data_as_of") or as_of,
                "analysis_timestamp": ts,
                "standalone_attractiveness": out.get("standalone_attractiveness"),
                "confidence_score": out.get("confidence_score"),
                "overall_risk_score": rp.get("overall_risk_score"),
                "risk_tier": rp.get("risk_tier"),
                "volatility_252d": hr.get("volatility_252d"),
                "beta_nifty50": hr.get("beta_nifty50"),
                "downside_beta": hr.get("downside_beta"),
                "max_drawdown": hr.get("max_drawdown"),
                "current_drawdown": hr.get("current_drawdown"),
                "var_95_1d": hr.get("var_95_1d"),
                "cvar_95_1d": hr.get("cvar_95_1d"),
                "capm_hurdle_rate": rr.get("capm_hurdle_rate"),
                "expected_return_20d": (er.get("short_term_20d") or {}).get("expected_return_pct"),
                "expected_return_60d": (er.get("medium_term_60d") or {}).get("expected_return_pct"),
                "expected_return_12m": (er.get("long_term_12m") or {}).get("expected_return_pct"),
                "expected_alpha_capm_12m": al.get("expected_alpha_capm_12m"),
                "realized_alpha_1y": al.get("realized_alpha_1y"),
                "sharpe_ratio": rm.get("sharpe_ratio"),
                "sortino_ratio": rm.get("sortino_ratio"),
                "risk_reward_ratio": rm.get("risk_reward_ratio"),
                "alignment_level": sa.get("alignment_level"),
                "fundamental_signal": sa.get("fundamental_signal"),
                "technical_signal": sa.get("technical_signal"),
                "news_signal": sa.get("news_signal"),
            })
        rows.sort(key=lambda r: (r.get("risk_reward_ratio") if r.get("risk_reward_ratio") is not None else -999), reverse=True)

        # Latest RBI G-Sec risk-free rate series
        cur.execute(
            """
            SELECT yield_date, instrument, tenor, yield_percent, source
            FROM risk_free_rates
            ORDER BY yield_date DESC
            LIMIT 60
            """
        )
        rfr = [
            {
                "date": r[0], "instrument": r[1], "tenor": r[2],
                "yield_percent": float(r[3]) if r[3] is not None else None,
                "source": r[4],
            }
            for r in cur.fetchall()
        ]
        rfr.reverse()

        return _clean({
            "companies": rows,
            "risk_free_rates": rfr,
            "latest_rfr": rfr[-1] if rfr else None,
        })
    finally:
        conn.close()


@router.get("/company/{symbol}", summary="Detailed Risk & Reward report and stored history for a company")
def risk_reward_company(
    symbol: str,
    as_of_date: Optional[date] = Query(None, description="Optional historical snapshot date"),
    run_if_missing: bool = Query(True, description="Run multi-agent analysis if none is stored"),
):
    conn = get_connection()
    try:
        c = resolve_company(conn, symbol)
        if c is None:
            raise HTTPException(status_code=404, detail=f"Unknown company '{symbol}'")
        cur = conn.cursor()

        def _fetch_latest():
            if as_of_date is not None:
                cur.execute(
                    """
                    SELECT analysis_id, data_as_of, analysis_timestamp, confidence_score, structured_output
                    FROM agent_analyses
                    WHERE agent_type = 'RISK_REWARD' AND UPPER(entity_id) = UPPER(%s)
                      AND status = 'COMPLETED' AND data_as_of <= %s
                    ORDER BY data_as_of DESC, analysis_timestamp DESC
                    LIMIT 1
                    """,
                    (c.symbol, as_of_date),
                )
            else:
                cur.execute(
                    """
                    SELECT analysis_id, data_as_of, analysis_timestamp, confidence_score, structured_output
                    FROM agent_analyses
                    WHERE agent_type = 'RISK_REWARD' AND UPPER(entity_id) = UPPER(%s) AND status = 'COMPLETED'
                    ORDER BY data_as_of DESC, analysis_timestamp DESC
                    LIMIT 1
                    """,
                    (c.symbol,),
                )
            return cur.fetchone()

        row = _fetch_latest()
        if row is None and run_if_missing:
            from backend.orchestrator.service import OrchestrationService
            with OrchestrationService() as orch:
                res = orch.analyze_company(c.symbol, as_of_date=as_of_date)
                if res.status == "FAILED" and not res.data:
                    raise HTTPException(status_code=422, detail=f"Risk & Reward analysis failed: {res.errors}")
            row = _fetch_latest()

        if row is None:
            raise HTTPException(status_code=404, detail=f"No stored Risk & Reward analysis for {c.symbol}")

        # Historical snapshots for this company
        cur.execute(
            """
            SELECT DISTINCT ON (data_as_of)
                   data_as_of, analysis_timestamp,
                   structured_output->>'standalone_attractiveness' AS attr,
                   (structured_output->'risk_profile'->>'overall_risk_score')::float AS risk_score,
                   (structured_output->'historical_risk'->>'volatility_252d')::float AS vol_1y,
                   (structured_output->'expected_return'->'long_term_12m'->>'expected_return_pct')::float AS er_12m,
                   (structured_output->'alpha_assessment'->>'expected_alpha_capm_12m')::float AS alpha_12m,
                   (structured_output->'risk_adjusted_metrics'->>'sharpe_ratio')::float AS sharpe,
                   (structured_output->'risk_adjusted_metrics'->>'risk_reward_ratio')::float AS rr_ratio
            FROM agent_analyses
            WHERE agent_type = 'RISK_REWARD' AND UPPER(entity_id) = UPPER(%s) AND status = 'COMPLETED'
            ORDER BY data_as_of DESC, analysis_timestamp DESC
            LIMIT 90
            """,
            (c.symbol,),
        )
        history = [
            {
                "data_as_of": r[0], "analysis_timestamp": r[1],
                "attractiveness": r[2], "overall_risk_score": r[3],
                "volatility_252d": r[4], "expected_return_12m": r[5],
                "expected_alpha_12m": r[6], "sharpe_ratio": r[7], "risk_reward_ratio": r[8],
            }
            for r in cur.fetchall()
        ]
        history.reverse()

        # Check for stored EXPLAINER narrative
        cur.execute(
            """
            SELECT analysis_id, data_as_of, analysis_timestamp, structured_output
            FROM agent_analyses
            WHERE agent_type = 'EXPLAINER' AND UPPER(entity_id) = UPPER(%s) AND status = 'COMPLETED'
            ORDER BY data_as_of DESC, analysis_timestamp DESC
            LIMIT 1
            """,
            (c.symbol,),
        )
        ex_row = cur.fetchone()
        explainer = None
        if ex_row:
            explainer = {
                "analysis_id": ex_row[0], "data_as_of": ex_row[1],
                "analysis_timestamp": ex_row[2], "output": ex_row[3],
            }

        return _clean({
            "company": {"symbol": c.symbol, "name": c.company_name, "sector": c.sector_name},
            "analysis_id": row[0],
            "data_as_of": row[1],
            "analysis_timestamp": row[2],
            "confidence_score": float(row[3]) if row[3] is not None else None,
            "output": row[4],
            "history": history,
            "explainer": explainer,
        })
    finally:
        conn.close()
