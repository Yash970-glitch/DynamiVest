"""
Fundamental page endpoints: Screener-style financial statements with growth per
line item, a company snapshot and an industry peer comparison.

Statements are shown as filed (in Rs crore). Derived lines follow the
research report's conventions: revenue falls back to total income less other
income, net profit is profit before tax less tax, and operating profit is
profit before tax plus interest and depreciation less other income.
"""

from datetime import date, timedelta
from statistics import median
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query

from backend.agents.common.symbol_resolver import resolve_company
from backend.database.connection import get_connection

router = APIRouter(prefix="/fundamentals", tags=["Fundamentals"])
CR = 1e7


def _n(v) -> Optional[float]:
    return None if v is None else float(v)


def _cr(v) -> Optional[float]:
    return None if v is None else round(float(v) / CR, 2)


def _add(*vals) -> Optional[float]:
    vs = [v for v in vals if v is not None]
    return sum(vs) if vs else None


def _sub(a, b) -> Optional[float]:
    return None if a is None else a - (b or 0)


def _div(a, b) -> Optional[float]:
    return None if a is None or not b else a / b


def _growth(cur: Optional[float], prev: Optional[float]) -> Optional[float]:
    if cur is None or prev is None or prev == 0:
        return None
    if prev < 0:  # growth from a loss is not meaningful as a percentage
        return None
    return round((cur / prev - 1) * 100, 1)


def _rows(cur, table: str, company_id: int, period_type: str, limit: int) -> List[Dict[str, Any]]:
    cur.execute(
        f"SELECT * FROM {table} WHERE company_id = %s AND period_type = %s ORDER BY period_end DESC LIMIT %s",
        (company_id, period_type, limit),
    )
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    rows.reverse()
    for r in rows:
        for k, v in list(r.items()):
            if hasattr(v, "as_integer_ratio") or type(v).__name__ == "Decimal":
                r[k] = float(v)
    return rows


def _is_financial(sector: Optional[str], industry: Optional[str]) -> bool:
    s, i = sector or "", industry or ""
    return "Bank" in s or "Financial" in s or "Bank" in i


# ---------------------------------------------------------------------------
# line definitions: (key, label, fn(row) -> rupees or ratio, kind, style)
# kind: money (Rs cr), pct (ratio shown as %), num (per-share or plain)
# ---------------------------------------------------------------------------

def _revenue(r):
    rev = r.get("revenue_from_operations")
    if rev is None and r.get("total_income") is not None:
        rev = r["total_income"] - (r.get("other_income") or 0)
    return rev


def _op_profit(r):
    pbt = r.get("profit_before_tax")
    if pbt is None:
        return None
    return pbt + (r.get("finance_costs") or 0) + (r.get("depreciation_and_amortisation") or 0) - (r.get("other_income") or 0)


def _net_profit(r):
    pbt = r.get("profit_before_tax")
    if pbt is None:
        # some lenders file no PBT line; fall back to EPS x diluted shares
        eps, sh = r.get("eps"), r.get("diluted_outstanding_shares")
        return eps * sh if eps is not None and sh else None
    return pbt - (r.get("tax_expense") or 0)


def _pnl_lines(fin: bool) -> List[tuple]:
    if fin:
        return [
            ("revenue", "Revenue", _revenue, "money", "bold"),
            ("interest", "Interest expended", lambda r: r.get("finance_costs"), "money", ""),
            ("expenses", "Operating expenses", lambda r: _sub(_sub(r.get("total_expenses"), r.get("finance_costs")), r.get("depreciation_and_amortisation")), "money", ""),
            ("employee", "  Employee cost", lambda r: r.get("employee_benefit_expense"), "money", "sub"),
            ("op_profit", "Financing profit", lambda r: _sub(_add(r.get("profit_before_tax"), r.get("depreciation_and_amortisation")), r.get("other_income")) if r.get("profit_before_tax") is not None else None, "money", "bold"),
            ("opm", "Financing margin %", lambda r: _div(_sub(_add(r.get("profit_before_tax"), r.get("depreciation_and_amortisation")), r.get("other_income")), _revenue(r)), "pct", "muted"),
            ("other_income", "Other income", lambda r: r.get("other_income"), "money", ""),
            ("depreciation", "Depreciation", lambda r: r.get("depreciation_and_amortisation"), "money", ""),
            ("pbt", "Profit before tax", lambda r: r.get("profit_before_tax"), "money", "bold"),
            ("tax_pct", "Tax %", lambda r: _div(r.get("tax_expense"), r.get("profit_before_tax")), "pct", "muted"),
            ("net_profit", "Net profit", _net_profit, "money", "bold"),
            ("eps", "EPS (Rs)", lambda r: r.get("eps"), "num", ""),
        ]
    return [
        ("revenue", "Sales", _revenue, "money", "bold"),
        ("expenses", "Expenses", lambda r: _sub(_revenue(r), _op_profit(r)) if _op_profit(r) is not None else None, "money", ""),
        ("materials", "  Material cost", lambda r: _add(r.get("cost_of_materials_consumed"), r.get("purchases_of_stock_in_trade"), r.get("changes_in_inventories")), "money", "sub"),
        ("employee", "  Employee cost", lambda r: r.get("employee_benefit_expense"), "money", "sub"),
        ("other_exp", "  Other expenses", lambda r: r.get("other_expenses"), "money", "sub"),
        ("op_profit", "Operating profit", _op_profit, "money", "bold"),
        ("opm", "OPM %", lambda r: _div(_op_profit(r), _revenue(r)), "pct", "muted"),
        ("other_income", "Other income", lambda r: r.get("other_income"), "money", ""),
        ("interest", "Interest", lambda r: r.get("finance_costs"), "money", ""),
        ("depreciation", "Depreciation", lambda r: r.get("depreciation_and_amortisation"), "money", ""),
        ("pbt", "Profit before tax", lambda r: r.get("profit_before_tax"), "money", "bold"),
        ("tax_pct", "Tax %", lambda r: _div(r.get("tax_expense"), r.get("profit_before_tax")), "pct", "muted"),
        ("net_profit", "Net profit", _net_profit, "money", "bold"),
        ("npm", "Net margin %", lambda r: _div(_net_profit(r), _revenue(r)), "pct", "muted"),
        ("eps", "EPS (Rs)", lambda r: r.get("eps"), "num", ""),
    ]


BS_LINES = [
    ("equity_capital", "Equity capital", lambda r: r.get("equity_capital"), "money", ""),
    ("reserves", "Reserves", lambda r: r.get("reserves"), "money", ""),
    ("total_equity", "Shareholders' equity", lambda r: r.get("total_equity"), "money", "bold"),
    ("borrowings", "Borrowings", lambda r: _add(r.get("borrowings_current"), r.get("borrowings_noncurrent")), "money", ""),
    ("payables", "Trade payables", lambda r: _add(r.get("trade_payables_current"), r.get("trade_payables_noncurrent")), "money", ""),
    ("other_liab", "Other liabilities", lambda r: _sub(_sub(r.get("total_liabilities"), _add(r.get("borrowings_current"), r.get("borrowings_noncurrent"))), _add(r.get("trade_payables_current"), r.get("trade_payables_noncurrent"))), "money", ""),
    ("total_liab", "Total liabilities", lambda r: r.get("total_liabilities"), "money", "bold"),
    ("fixed_assets", "Fixed assets", lambda r: _add(r.get("property_plant_equipment"), r.get("intangible_assets")), "money", ""),
    ("cwip", "Capital work in progress", lambda r: r.get("capital_work_in_progress"), "money", ""),
    ("investments", "Investments", lambda r: _add(r.get("current_investments"), r.get("noncurrent_investments")), "money", ""),
    ("inventories", "Inventories", lambda r: r.get("inventories"), "money", ""),
    ("receivables", "Trade receivables", lambda r: _add(r.get("trade_receivables_current"), r.get("trade_receivables_noncurrent")), "money", ""),
    ("cash", "Cash & bank", lambda r: _add(r.get("cash_and_cash_equivalents"), r.get("other_bank_balances")), "money", ""),
    ("total_assets", "Total assets", lambda r: r.get("total_assets"), "money", "bold"),
]

CF_LINES = [
    ("cfo", "Cash from operations", lambda r: r.get("cash_flows_from_operating_activities"), "money", "bold"),
    ("capex", "  Capital expenditure", lambda r: _add(r.get("purchase_of_ppe"), r.get("purchase_of_intangible_assets"), r.get("purchase_of_fixed_intangible_assets")), "money", "sub"),
    ("fcf", "Free cash flow", lambda r: None if r.get("cash_flows_from_operating_activities") is None else r["cash_flows_from_operating_activities"] - abs(_add(r.get("purchase_of_ppe"), r.get("purchase_of_intangible_assets"), r.get("purchase_of_fixed_intangible_assets")) or 0), "money", "bold"),
    ("cfi", "Cash from investing", lambda r: r.get("cash_flows_from_investing_activities"), "money", ""),
    ("cff", "Cash from financing", lambda r: r.get("cash_flows_from_financing_activities"), "money", ""),
    ("dividends", "  Dividends paid", lambda r: r.get("dividends_paid_financing"), "money", "sub"),
    ("net_cf", "Net cash flow", lambda r: r.get("net_cash_flow"), "money", "bold"),
]

RATIO_LINES = [
    ("roe", "ROE %", "pct"), ("roce", "ROCE %", "pct"), ("roic", "ROIC %", "pct"),
    ("ebitda_margin", "EBITDA margin %", "pct"), ("debt_to_equity", "Debt / equity", "num"),
    ("interest_coverage", "Interest coverage (x)", "num"), ("current_ratio", "Current ratio", "num"),
    ("receivable_days", "Debtor days", "num"), ("inventory_days", "Inventory days", "num"),
    ("payable_days", "Payable days", "num"), ("cash_conversion_cycle", "Cash conversion cycle (days)", "num"),
    ("cfo_to_pat", "CFO / net profit (x)", "num"), ("asset_turnover", "Asset turnover (x)", "num"),
]


def _prior_index(ends: List[date], i: int, period_type: str) -> Optional[int]:
    """Index of the comparable earlier period: last year for annual, same quarter last year for quarterly."""
    if period_type == "annual":
        return i - 1 if i > 0 and 300 <= (ends[i] - ends[i - 1]).days <= 430 else None
    target = ends[i] - timedelta(days=365)
    for j in range(i - 1, -1, -1):
        if abs((ends[j] - target).days) <= 20:
            return j
    return None


def _build(rows: List[Dict], lines: List[tuple], period_type: str, ttm: Optional[Dict] = None) -> Dict[str, Any]:
    ends = [r["period_end"] for r in rows]
    out = []
    for key, label, fn, kind, style in lines:
        vals = []
        for r in rows:
            try:
                vals.append(fn(r))
            except TypeError:
                vals.append(None)
        if all(v is None for v in vals):
            continue
        growth = []
        for i, v in enumerate(vals):
            j = _prior_index(ends, i, period_type)
            growth.append(_growth(v, vals[j]) if kind != "pct" and j is not None else None)
        line = {
            "key": key, "label": label.strip(), "indent": label.startswith("  "), "kind": kind, "style": style,
            "values": [(_cr(v) if kind == "money" else (None if v is None else round(v * 100, 1) if kind == "pct" else round(v, 2))) for v in vals],
            "growth": growth,
        }
        if ttm is not None:
            tv = ttm.get(key)
            line["ttm"] = None if tv is None else (_cr(tv) if kind == "money" else round(tv * 100, 1) if kind == "pct" else round(tv, 2))
        out.append(line)
    return {"periods": [{"label": _label(r, period_type), "end": r["period_end"], "result_date": r.get("result_date")} for r in rows], "lines": out}


def _label(r, period_type) -> str:
    d = r["period_end"]
    return d.strftime("%b %Y")


def _ttm(quarters: List[Dict], lines: List[tuple]) -> Optional[Dict[str, float]]:
    q = quarters[-4:]
    if len(q) < 4 or not 250 <= (q[-1]["period_end"] - q[0]["period_end"]).days <= 300:
        return None
    summed = {}
    keys = set().union(*[r.keys() for r in q])
    for k in keys:
        vals = [r.get(k) for r in q]
        if all(isinstance(v, (int, float)) for v in vals):
            summed[k] = sum(vals)
    out = {}
    for key, _, fn, kind, _ in lines:
        try:
            out[key] = fn(summed)
        except TypeError:
            out[key] = None
    out["_end"] = q[-1]["period_end"]
    return out


def _cagr(vals: List[Optional[float]], years: int) -> Optional[float]:
    if len(vals) <= years or vals[-1] is None or vals[-1 - years] is None or vals[-1 - years] <= 0 or vals[-1] <= 0:
        return None
    return round(((vals[-1] / vals[-1 - years]) ** (1 / years) - 1) * 100, 1)


def _company(conn, symbol: str):
    c = resolve_company(conn, symbol)
    if c is None:
        raise HTTPException(status_code=404, detail=f"Unknown company '{symbol}'")
    cur = conn.cursor()
    cur.execute(
        """SELECT c.company_id, c.symbol, c.company_name, s.sector_name, i.industry_name, c.industry_id, c.sector_id,
                  c.website, c.company_description
           FROM companies c LEFT JOIN sectors s ON s.sector_id = c.sector_id LEFT JOIN industries i ON i.industry_id = c.industry_id
           WHERE c.company_id = %s""",
        (c.company_id,),
    )
    r = cur.fetchone()
    return dict(zip(["company_id", "symbol", "name", "sector", "industry", "industry_id", "sector_id", "website", "description"], r))


def _snapshot(cur, company_ids: List[int]) -> Dict[int, Dict[str, Any]]:
    """Latest close, TTM figures and latest annual ratios for each company."""
    if not company_ids:
        return {}
    cur.execute(
        """
        SELECT DISTINCT ON (company_id) company_id, (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date, close_price
        FROM price_history_clean WHERE company_id = ANY(%s) AND timeframe = '1d'
        ORDER BY company_id, candle_datetime DESC
        """,
        (company_ids,),
    )
    px = {r[0]: (r[1], float(r[2])) for r in cur.fetchall()}
    cur.execute(
        """
        SELECT company_id, period_end, revenue_from_operations, total_income, other_income, profit_before_tax, tax_expense, total_expenses,
               eps, diluted_outstanding_shares, finance_costs, depreciation_and_amortisation
        FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY company_id ORDER BY period_end DESC) AS rn
            FROM income_statement_preferred WHERE company_id = ANY(%s) AND period_type = 'quarterly'
        ) t WHERE rn <= 8 ORDER BY company_id, period_end
        """,
        (company_ids,),
    )
    cols = [d[0] for d in cur.description]
    quarters: Dict[int, List[Dict]] = {}
    for row in cur.fetchall():
        d = {k: (float(v) if type(v).__name__ == "Decimal" else v) for k, v in zip(cols, row)}
        quarters.setdefault(d["company_id"], []).append(d)
    cur.execute(
        """
        SELECT DISTINCT ON (company_id) company_id, period_end_date, roe, roce, debt_to_equity, revenue_yoy_growth, pat_yoy_growth,
               ebitda_margin, pat_margin, dividend_yield
        FROM fundamental_features WHERE company_id = ANY(%s) AND period_type = 'annual'
        ORDER BY company_id, period_end_date DESC
        """,
        (company_ids,),
    )
    feats = {r[0]: r[1:] for r in cur.fetchall()}
    cur.execute(
        """
        SELECT DISTINCT ON (company_id) company_id, total_equity, diluted_outstanding_shares
        FROM balance_sheet_preferred b JOIN LATERAL (
            SELECT diluted_outstanding_shares FROM income_statement_preferred i
            WHERE i.company_id = b.company_id AND i.period_type = 'annual' ORDER BY period_end DESC LIMIT 1) s ON TRUE
        WHERE company_id = ANY(%s) AND period_type = 'annual'
        ORDER BY company_id, period_end DESC
        """,
        (company_ids,),
    )
    eq = {r[0]: (_n(r[1]), _n(r[2])) for r in cur.fetchall()}
    out = {}
    for cid in company_ids:
        q = quarters.get(cid, [])
        lines = [("revenue", "", _revenue, "", ""), ("net_profit", "", _net_profit, "", ""), ("eps", "", lambda r: r.get("eps"), "", "")]
        ttm = _ttm(q, lines) or {}
        prev = _ttm(q[:-4], lines) if len(q) >= 8 else None
        d, close = px.get(cid, (None, None))
        shares = (q[-1].get("diluted_outstanding_shares") if q else None) or (eq.get(cid, (None, None))[1])
        f = feats.get(cid)
        equity = eq.get(cid, (None, None))[0]
        mcap = close * shares if close and shares else None
        out[cid] = {
            "price": close, "price_date": d,
            "market_cap_cr": None if mcap is None else round(mcap / CR, 0),
            "sales_ttm_cr": _cr(ttm.get("revenue")), "profit_ttm_cr": _cr(ttm.get("net_profit")),
            "eps_ttm": None if ttm.get("eps") is None else round(ttm["eps"], 2),
            "pe": round(close / ttm["eps"], 1) if close and ttm.get("eps") and ttm["eps"] > 0 else None,
            "pb": round(mcap / equity, 2) if mcap and equity and equity > 0 else None,
            "sales_growth_ttm": _growth(ttm.get("revenue"), prev.get("revenue")) if prev else None,
            "profit_growth_ttm": _growth(ttm.get("net_profit"), prev.get("net_profit")) if prev else None,
            "ttm_end": ttm.get("_end"),
            "fy_end": f[0] if f else None,
            "roe": None if not f or f[1] is None else round(float(f[1]) * 100, 1),
            "roce": None if not f or f[2] is None else round(float(f[2]) * 100, 1),
            "debt_to_equity": None if not f or f[3] is None else round(float(f[3]), 2),
            "opm": None if not f or f[6] is None else round(float(f[6]) * 100, 1),
            "npm": None if not f or f[7] is None else round(float(f[7]) * 100, 1),
            "dividend_yield": None if not f or f[8] is None else round(float(f[8]) * 100, 2),
        }
    return out


@router.get("/{symbol}/statements", summary="Financial statements with growth per line item")
def statements(symbol: str, period: str = Query("annual", pattern="^(annual|quarterly)$")):
    conn = get_connection()
    try:
        co = _company(conn, symbol)
        cur = conn.cursor()
        fin = _is_financial(co["sector"], co["industry"])
        pnl_lines = _pnl_lines(fin)
        limit = 12 if period == "annual" else 13
        inc = _rows(cur, "income_statement", co["company_id"], period, limit)
        quarters = _rows(cur, "income_statement", co["company_id"], "quarterly", 8)
        ttm = _ttm(quarters, pnl_lines) if period == "annual" else None
        pnl = _build(inc, pnl_lines, period, ttm=ttm)
        if ttm:
            pnl["ttm_end"] = ttm["_end"]
        out: Dict[str, Any] = {"company": {k: co[k] for k in ("symbol", "name", "sector", "industry", "website", "description")},
                               "is_financial": fin, "period": period, "units": "Rs crore", "pnl": pnl}
        snap = _snapshot(cur, [co["company_id"]]).get(co["company_id"], {})
        out["snapshot"] = snap
        if period == "annual":
            bs = _rows(cur, "balance_sheet", co["company_id"], "annual", limit)
            cf = _rows(cur, "cash_flow_statement", co["company_id"], "annual", limit)
            out["balance_sheet"] = _build(bs, BS_LINES, "annual")
            out["cash_flow"] = _build(cf, CF_LINES, "annual")
            cur.execute(
                f"SELECT period_end_date, {', '.join(k for k, _, _ in RATIO_LINES)} FROM fundamental_features "
                "WHERE company_id = %s AND period_type = 'annual' ORDER BY period_end_date DESC LIMIT %s",
                (co["company_id"], limit),
            )
            fr = list(reversed(cur.fetchall()))
            out["ratios"] = {
                "periods": [{"label": r[0].strftime("%b %Y"), "end": r[0]} for r in fr],
                "lines": [
                    {"key": k, "label": lbl, "kind": kind,
                     "values": [None if r[i + 1] is None else round(float(r[i + 1]) * (100 if kind == "pct" else 1), 1 if kind == "pct" else 2) for r in fr]}
                    for i, (k, lbl, kind) in enumerate(RATIO_LINES)
                    if any(r[i + 1] is not None for r in fr)
                ],
            }
            # Screener-style compounded growth boxes
            def series(key):
                ln = next((l for l in pnl["lines"] if l["key"] == key), None)
                return ln["values"] if ln else []
            out["compounded"] = {
                "sales": {f"{y}y": _cagr(series("revenue"), y) for y in (3, 5, 10)},
                "profit": {f"{y}y": _cagr(series("net_profit"), y) for y in (3, 5, 10)},
                "eps": {f"{y}y": _cagr(series("eps"), y) for y in (3, 5, 10)},
            }
            out["compounded"]["sales"]["ttm"] = snap.get("sales_growth_ttm")
            out["compounded"]["profit"]["ttm"] = snap.get("profit_growth_ttm")
        return out
    finally:
        conn.close()


@router.get("/{symbol}/peers", summary="Industry peers with valuation and quality metrics")
def peers(symbol: str, limit: int = Query(15, ge=2, le=60)):
    conn = get_connection()
    try:
        co = _company(conn, symbol)
        cur = conn.cursor()
        cur.execute("SELECT company_id, symbol, company_name FROM companies WHERE industry_id = %s", (co["industry_id"],))
        group = cur.fetchall()
        basis = "industry"
        if len(group) < 4 and co["sector_id"] is not None:
            cur.execute("SELECT company_id, symbol, company_name FROM companies WHERE sector_id = %s", (co["sector_id"],))
            group = cur.fetchall()
            basis = "sector"
        snaps = _snapshot(cur, [g[0] for g in group])
        rows = [{"symbol": s, "name": n, "is_self": cid == co["company_id"], **snaps.get(cid, {})} for cid, s, n in group]
        rows.sort(key=lambda r: -(r.get("market_cap_cr") or 0))
        self_row = next((r for r in rows if r["is_self"]), None)
        top = rows[:limit]
        if self_row and self_row not in top:
            top.append(self_row)
        keys = ["market_cap_cr", "pe", "pb", "roe", "roce", "opm", "npm", "sales_growth_ttm", "profit_growth_ttm", "debt_to_equity", "dividend_yield"]
        med = {}
        for k in keys:
            vals = [r[k] for r in rows if r.get(k) is not None]
            med[k] = round(median(vals), 2) if vals else None
        return {"company": co["symbol"], "basis": basis, "group": co["industry"] if basis == "industry" else co["sector"],
                "count": len(rows), "peers": top, "median": med}
    finally:
        conn.close()


@router.get("/covered", summary="Companies the agent analysed recently, and the largest companies")
def covered(limit: int = Query(20, ge=1, le=100)):
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT a.entity_id, c.company_name, MAX(a.analysis_timestamp) AS at
            FROM agent_analyses a JOIN companies c ON c.symbol = a.entity_id
            WHERE a.agent_type = 'FUNDAMENTAL' AND a.status = 'COMPLETED'
            GROUP BY 1, 2 ORDER BY at DESC LIMIT %s
            """,
            (limit,),
        )
        recent = [{"symbol": r[0], "name": r[1], "at": r[2]} for r in cur.fetchall()]
        cur.execute("SELECT c.company_id, c.symbol, c.company_name, s.sector_name FROM companies c LEFT JOIN sectors s ON s.sector_id = c.sector_id")
        cos = cur.fetchall()
        snaps = _snapshot(cur, [r[0] for r in cos])
        rows = [{"symbol": s, "name": n, "sector": sec, **snaps.get(cid, {})} for cid, s, n, sec in cos]
        rows.sort(key=lambda r: -(r.get("market_cap_cr") or 0))
        return {"recent": recent, "largest": rows[:limit]}
    finally:
        conn.close()
