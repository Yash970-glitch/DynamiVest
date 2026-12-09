"""
Screener.in-style Stock Screener API:
- Cached NIFTY 500 / NSE universe snapshot combining latest prices, TTM figures,
  annual fundamental ratios, and daily technical features.
- Safe recursive-descent query parser supporting Screener.in multi-word metric
  names, AND / OR / parentheses, comparison operators, and metric-to-metric rules.
- Preset screens, sector/index filtering, custom sorting, and pagination.
"""

import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.api.routes.fundamentals import CR, _cr, _growth, _net_profit, _n, _revenue, _ttm
from backend.api.routes.insights import _clean
from backend.database.connection import get_connection

router = APIRouter(prefix="/screener", tags=["Screener"])

# ---------------------------------------------------------------------------
# Metric catalog (Screener.in naming + aliases)
# ---------------------------------------------------------------------------

METRICS: List[Dict[str, Any]] = [
    {"key": "market_cap_cr", "label": "Market Capitalization", "short": "Mkt Cap ₹Cr", "unit": "cr", "group": "Valuation",
     "aliases": ["market capitalization", "market capitalisation", "market cap", "mar cap", "mcap"]},
    {"key": "price", "label": "Current price", "short": "CMP ₹", "unit": "rs", "group": "Valuation",
     "aliases": ["current price", "cmp", "price", "close", "last price"]},
    {"key": "pe", "label": "Price to Earning", "short": "P/E", "unit": "x", "group": "Valuation",
     "aliases": ["price to earning", "stock p/e", "p/e", "pe", "pe ratio"]},
    {"key": "pb", "label": "Price to book value", "short": "P/B", "unit": "x", "group": "Valuation",
     "aliases": ["price to book value", "price to book", "p/b", "pb", "pb ratio"]},
    {"key": "ev_ebitda", "label": "EV to EBITDA", "short": "EV/EBITDA", "unit": "x", "group": "Valuation",
     "aliases": ["ev to ebitda", "ev/ebitda", "ev_ebitda", "ev ebitda"]},
    {"key": "peg", "label": "PEG Ratio", "short": "PEG", "unit": "x", "group": "Valuation",
     "aliases": ["peg ratio", "peg"]},
    {"key": "dividend_yield", "label": "Dividend yield", "short": "Div Yld %", "unit": "pct", "group": "Valuation",
     "aliases": ["dividend yield", "div yield", "div yld"]},
    {"key": "earnings_yield", "label": "Earnings yield", "short": "Earn Yld %", "unit": "pct", "group": "Valuation",
     "aliases": ["earnings yield"]},
    {"key": "fcf_yield", "label": "FCF yield", "short": "FCF Yld %", "unit": "pct", "group": "Valuation",
     "aliases": ["fcf yield", "free cash flow yield"]},

    {"key": "roe", "label": "Return on equity", "short": "ROE %", "unit": "pct", "group": "Profitability",
     "aliases": ["return on equity", "roe"]},
    {"key": "roce", "label": "Return on capital employed", "short": "ROCE %", "unit": "pct", "group": "Profitability",
     "aliases": ["return on capital employed", "roce"]},
    {"key": "roa", "label": "Return on assets", "short": "ROA %", "unit": "pct", "group": "Profitability",
     "aliases": ["return on assets", "roa"]},
    {"key": "roic", "label": "ROIC", "short": "ROIC %", "unit": "pct", "group": "Profitability",
     "aliases": ["roic", "return on invested capital"]},
    {"key": "opm", "label": "OPM", "short": "OPM %", "unit": "pct", "group": "Profitability",
     "aliases": ["opm", "ebitda margin", "operating profit margin"]},
    {"key": "npm", "label": "NPM", "short": "NPM %", "unit": "pct", "group": "Profitability",
     "aliases": ["npm", "pat margin", "net profit margin"]},
    {"key": "gross_margin", "label": "Gross margin", "short": "Gross Mgn %", "unit": "pct", "group": "Profitability",
     "aliases": ["gross margin", "gpm"]},

    {"key": "sales_ttm_cr", "label": "Sales TTM", "short": "Sales TTM ₹Cr", "unit": "cr", "group": "Growth",
     "aliases": ["sales ttm", "sales", "revenue ttm"]},
    {"key": "profit_ttm_cr", "label": "Profit TTM", "short": "Profit TTM ₹Cr", "unit": "cr", "group": "Growth",
     "aliases": ["profit ttm", "net profit", "pat ttm"]},
    {"key": "sales_growth_ttm", "label": "Sales growth", "short": "Sales Gr %", "unit": "pct", "group": "Growth",
     "aliases": ["sales growth", "sales growth ttm", "revenue growth"]},
    {"key": "profit_growth_ttm", "label": "Profit growth", "short": "Profit Gr %", "unit": "pct", "group": "Growth",
     "aliases": ["profit growth", "profit growth ttm", "pat growth"]},
    {"key": "sales_growth_yoy", "label": "Sales growth YoY", "short": "Sales YoY %", "unit": "pct", "group": "Growth",
     "aliases": ["sales growth yoy", "revenue yoy growth"]},
    {"key": "profit_growth_yoy", "label": "Profit growth YoY", "short": "Profit YoY %", "unit": "pct", "group": "Growth",
     "aliases": ["profit growth yoy", "pat yoy growth"]},

    {"key": "debt_to_equity", "label": "Debt to equity", "short": "D/E", "unit": "x", "group": "Leverage & Cash",
     "aliases": ["debt to equity", "debt/equity", "d/e", "debt equity"]},
    {"key": "interest_coverage", "label": "Interest Coverage Ratio", "short": "Int Cov", "unit": "x", "group": "Leverage & Cash",
     "aliases": ["interest coverage ratio", "interest coverage", "icr"]},
    {"key": "current_ratio", "label": "Current ratio", "short": "Curr Ratio", "unit": "x", "group": "Leverage & Cash",
     "aliases": ["current ratio"]},
    {"key": "cfo_to_pat", "label": "CFO to PAT", "short": "CFO/PAT", "unit": "x", "group": "Leverage & Cash",
     "aliases": ["cfo to pat", "cfo/pat", "cash conversion"]},
    {"key": "fcf_to_pat", "label": "FCF to PAT", "short": "FCF/PAT", "unit": "x", "group": "Leverage & Cash",
     "aliases": ["fcf to pat", "fcf/pat"]},
    {"key": "asset_turnover", "label": "Asset turnover", "short": "Asset Turn", "unit": "x", "group": "Leverage & Cash",
     "aliases": ["asset turnover"]},
    {"key": "cash_conversion_cycle", "label": "Cash conversion cycle", "short": "CCC Days", "unit": "days", "group": "Leverage & Cash",
     "aliases": ["cash conversion cycle", "ccc"]},

    {"key": "return_5d", "label": "Return 5D", "short": "5D %", "unit": "pct", "group": "Technical",
     "aliases": ["return 5d", "5d return"]},
    {"key": "return_20d", "label": "Return 20D", "short": "20D %", "unit": "pct", "group": "Technical",
     "aliases": ["return 20d", "1m return", "20d return"]},
    {"key": "return_60d", "label": "Return 60D", "short": "60D %", "unit": "pct", "group": "Technical",
     "aliases": ["return 60d", "3m return", "60d return"]},
    {"key": "rsi_14", "label": "RSI", "short": "RSI 14", "unit": "num", "group": "Technical",
     "aliases": ["rsi", "rsi 14", "rsi14"]},
    {"key": "from_52w_high", "label": "From 52W high", "short": "52W High %", "unit": "pct", "group": "Technical",
     "aliases": ["from 52w high", "drawdown 52w", "down from 52w high"]},
    {"key": "price_vs_ema50", "label": "Price vs EMA50", "short": "vs EMA50 %", "unit": "pct", "group": "Technical",
     "aliases": ["price vs ema50", "vs ema50"]},
    {"key": "price_vs_ema200", "label": "Price vs EMA200", "short": "vs EMA200 %", "unit": "pct", "group": "Technical",
     "aliases": ["price vs ema200", "vs ema200"]},
    {"key": "volatility_20d", "label": "Volatility 20D", "short": "Vol 20D %", "unit": "pct", "group": "Technical",
     "aliases": ["volatility 20d", "volatility"]},
    {"key": "volume_ratio_20d", "label": "Volume ratio", "short": "Vol ×", "unit": "x", "group": "Technical",
     "aliases": ["volume ratio", "volume multiple"]},
]

ALIAS_MAP: Dict[str, str] = {}
for _m in METRICS:
    ALIAS_MAP[_m["key"].lower()] = _m["key"]
    ALIAS_MAP[_m["label"].lower()] = _m["key"]
    for _al in _m["aliases"]:
        ALIAS_MAP[_al.lower()] = _m["key"]

PRESETS: List[Dict[str, Any]] = [
    {
        "id": "quality_compounders",
        "name": "Quality Compounders",
        "description": "Large/mid-cap businesses with high ROE & ROCE, low leverage, and consistent sales growth.",
        "query": "Market Capitalization > 5000 AND\nReturn on equity > 18 AND\nReturn on capital employed > 20 AND\nDebt to equity < 0.5 AND\nSales growth > 10",
        "sort_by": "roce",
        "columns": ["market_cap_cr", "price", "pe", "roce", "roe", "debt_to_equity", "sales_growth_ttm", "profit_growth_ttm"],
    },
    {
        "id": "magic_formula",
        "name": "Magic Formula (Value + ROCE)",
        "description": "High return on capital employed at reasonable earnings multiples (Joel Greenblatt style).",
        "query": "Market Capitalization > 1000 AND\nReturn on capital employed > 20 AND\nPrice to Earning > 0 AND\nPrice to Earning < 22",
        "sort_by": "roce",
        "columns": ["market_cap_cr", "price", "pe", "ev_ebitda", "roce", "roe", "opm", "debt_to_equity"],
    },
    {
        "id": "high_growth",
        "name": "High Growth Leaders",
        "description": "Strong TTM revenue and profit acceleration backed by healthy return on equity.",
        "query": "Sales growth > 15 AND\nProfit growth > 20 AND\nReturn on equity > 15 AND\nMarket Capitalization > 1000",
        "sort_by": "profit_growth_ttm",
        "columns": ["market_cap_cr", "price", "pe", "sales_growth_ttm", "profit_growth_ttm", "roe", "opm", "return_60d"],
    },
    {
        "id": "cash_machines",
        "name": "Debt-Free Cash Machines",
        "description": "Virtually debt-free companies converting accounting profits cleanly into operating & free cash flow.",
        "query": "Debt to equity < 0.1 AND\nCFO to PAT > 0.8 AND\nFCF yield > 2 AND\nReturn on equity > 15",
        "sort_by": "fcf_yield",
        "columns": ["market_cap_cr", "price", "pe", "debt_to_equity", "cfo_to_pat", "fcf_yield", "roe", "roce"],
    },
    {
        "id": "dividend_value",
        "name": "Dividend & Value",
        "description": "Solid dividend yield with sustainable balance sheet and modest valuation.",
        "query": "Dividend yield > 2 AND\nReturn on equity > 12 AND\nDebt to equity < 0.6 AND\nPrice to Earning > 0 AND\nPrice to Earning < 25",
        "sort_by": "dividend_yield",
        "columns": ["market_cap_cr", "price", "pe", "dividend_yield", "roe", "debt_to_equity", "pb", "cfo_to_pat"],
    },
    {
        "id": "momentum_fundamentals",
        "name": "Momentum + Quality",
        "description": "Fundamentally strong stocks trading above 200-EMA with positive 3-month momentum.",
        "query": "Return on equity > 15 AND\nReturn 60D > 10 AND\nPrice vs EMA200 > 0 AND\nRSI > 50",
        "sort_by": "return_60d",
        "columns": ["market_cap_cr", "price", "pe", "roe", "return_20d", "return_60d", "rsi_14", "price_vs_ema200"],
    },
    {
        "id": "oversold_quality",
        "name": "Oversold Quality",
        "description": "High-ROE, low-debt businesses experiencing short-term RSI pullbacks.",
        "query": "Return on equity > 15 AND\nDebt to equity < 0.5 AND\nRSI < 38",
        "sort_by": "rsi_14",
        "sort_dir": "asc",
        "columns": ["market_cap_cr", "price", "pe", "roe", "roce", "debt_to_equity", "rsi_14", "from_52w_high"],
    },
]

# ---------------------------------------------------------------------------
# Safe Screener.in boolean query parser
# ---------------------------------------------------------------------------

_TOK_RE = re.compile(
    r"\s*(?:(>=|<=|!=|==|=|>|<)|(\()|(\))|([+-]?(?:\d+\.?\d*|\.\d+))|([A-Za-z_][A-Za-z0-9_/% ]*?)(?=\s*(?:>=|<=|!=|==|=|>|<|\(|\)|\bAND\b|\bOR\b|$)))",
    re.IGNORECASE,
)


def _tokenize(query: str) -> List[Tuple[str, str]]:
    tokens: List[Tuple[str, str]] = []
    pos = 0
    s = query.strip()
    while pos < len(s):
        while pos < len(s) and s[pos].isspace():
            pos += 1
        if pos >= len(s):
            break
        # Check keywords AND / OR at word boundary
        m_kw = re.match(r"\b(AND|OR)\b", s[pos:], re.IGNORECASE)
        if m_kw:
            tokens.append(("KW", m_kw.group(1).upper()))
            pos += m_kw.end()
            continue
        m_op = re.match(r"(>=|<=|!=|==|=|>|<)", s[pos:])
        if m_op:
            tokens.append(("OP", m_op.group(1)))
            pos += m_op.end()
            continue
        if s[pos] in "()":
            tokens.append(("PAREN", s[pos]))
            pos += 1
            continue
        m_num = re.match(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?=\s*(?:>=|<=|!=|==|=|>|<|\)|\bAND\b|\bOR\b|$))", s[pos:], re.IGNORECASE)
        if m_num:
            tokens.append(("NUM", m_num.group(0)))
            pos += m_num.end()
            continue
        # Multi-word metric identifier up to operator, paren, or AND/OR
        m_id = re.match(r"(.+?)(?=\s*(?:>=|<=|!=|==|=|>|<|\(|\)|\bAND\b|\bOR\b|$))", s[pos:], re.IGNORECASE)
        if m_id and m_id.group(1).strip():
            tokens.append(("IDENT", m_id.group(1).strip()))
            pos += m_id.end()
            continue
        raise ValueError(f"Unexpected syntax near '{s[pos:pos+24]}'")
    return tokens


def _compile_query(query: str) -> Callable[[Dict[str, Any]], bool]:
    if not query or not query.strip():
        return lambda row: True
    tokens = _tokenize(query)
    idx = 0

    def peek() -> Optional[Tuple[str, str]]:
        return tokens[idx] if idx < len(tokens) else None

    def consume() -> Tuple[str, str]:
        nonlocal idx
        t = tokens[idx]
        idx += 1
        return t

    def parse_operand() -> Callable[[Dict[str, Any]], Optional[float]]:
        t = peek()
        if t is None:
            raise ValueError("Unexpected end of query; expected a metric or number")
        kind, val = consume()
        if kind == "NUM":
            num_val = float(val)
            return lambda row: num_val
        if kind == "IDENT":
            key = ALIAS_MAP.get(val.lower())
            if not key:
                raise ValueError(f"Unknown metric '{val}'. Click a metric chip below to see valid names.")
            return lambda row: row.get(key)
        raise ValueError(f"Expected a metric or number, got '{val}'")

    def parse_primary() -> Callable[[Dict[str, Any]], bool]:
        t = peek()
        if t == ("PAREN", "("):
            consume()
            fn = parse_or()
            if peek() != ("PAREN", ")"):
                raise ValueError("Missing closing ')'")
            consume()
            return fn
        left = parse_operand()
        op_tok = peek()
        if op_tok is None or op_tok[0] != "OP":
            raise ValueError("Expected comparison operator (>, <, >=, <=, =, !=)")
        _, op = consume()
        right = parse_operand()

        def cmp_fn(row: Dict[str, Any]) -> bool:
            lv, rv = left(row), right(row)
            if lv is None or rv is None:
                return False
            if op == ">":
                return lv > rv
            if op == "<":
                return lv < rv
            if op == ">=":
                return lv >= rv
            if op == "<=":
                return lv <= rv
            if op in ("=", "=="):
                return lv == rv
            if op == "!=":
                return lv != rv
            return False

        return cmp_fn

    def parse_and() -> Callable[[Dict[str, Any]], bool]:
        fns = [parse_primary()]
        while peek() == ("KW", "AND"):
            consume()
            fns.append(parse_primary())
        return lambda row: all(f(row) for f in fns)

    def parse_or() -> Callable[[Dict[str, Any]], bool]:
        fns = [parse_and()]
        while peek() == ("KW", "OR"):
            consume()
            fns.append(parse_and())
        return lambda row: any(f(row) for f in fns)

    root = parse_or()
    if idx < len(tokens):
        raise ValueError(f"Unexpected token '{tokens[idx][1]}'")
    return root


# ---------------------------------------------------------------------------
# Cached universe builder
# ---------------------------------------------------------------------------

_CACHE: Dict[str, Any] = {"t": 0.0, "key": None, "data": None}
_LOCK = threading.Lock()


def _pct_val(v) -> Optional[float]:
    return None if v is None else round(float(v) * 100, 2)


def _num_val(v, d: int = 2) -> Optional[float]:
    return None if v is None else round(float(v), d)


def _load_universe() -> Dict[str, Any]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT c.company_id, c.symbol, c.company_name, s.sector_name, i.industry_name
            FROM companies c
            LEFT JOIN sectors s ON s.sector_id = c.sector_id
            LEFT JOIN industries i ON i.industry_id = c.industry_id
            ORDER BY c.symbol
            """
        )
        companies = cur.fetchall()
        cids = [r[0] for r in companies]

        # 1. Latest clean daily price
        cur.execute(
            """
            SELECT DISTINCT ON (company_id) company_id, (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date, close_price
            FROM price_history_clean
            WHERE timeframe = '1d'
            ORDER BY company_id, candle_datetime DESC
            """
        )
        px = {r[0]: (r[1], float(r[2])) for r in cur.fetchall()}

        # 2. TTM financials (last 8 quarters)
        cur.execute(
            """
            SELECT company_id, period_end, revenue_from_operations, total_income, other_income,
                   profit_before_tax, tax_expense, total_expenses, eps, diluted_outstanding_shares,
                   finance_costs, depreciation_and_amortisation
            FROM (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY company_id ORDER BY period_end DESC) AS rn
                FROM income_statement_preferred WHERE period_type = 'quarterly'
            ) t WHERE rn <= 8
            ORDER BY company_id, period_end
            """
        )
        q_cols = [d[0] for d in cur.description]
        quarters: Dict[int, List[Dict]] = {}
        for row in cur.fetchall():
            d = {k: (float(v) if type(v).__name__ == "Decimal" else v) for k, v in zip(q_cols, row)}
            quarters.setdefault(d["company_id"], []).append(d)

        # 3. Latest annual balance sheet equity & shares
        cur.execute(
            """
            SELECT DISTINCT ON (b.company_id) b.company_id, b.total_equity,
                   (SELECT i.diluted_outstanding_shares FROM income_statement_preferred i
                    WHERE i.company_id = b.company_id AND i.period_type = 'annual'
                    ORDER BY i.period_end DESC LIMIT 1) AS shares
            FROM balance_sheet_preferred b
            WHERE b.period_type = 'annual'
            ORDER BY b.company_id, b.period_end DESC
            """
        )
        eq_map = {r[0]: (_n(r[1]), _n(r[2])) for r in cur.fetchall()}

        # 4. Latest annual fundamental features
        cur.execute(
            """
            SELECT DISTINCT ON (company_id)
                   company_id, period_end_date,
                   roe, roce, roa, roic,
                   ebitda_margin, pat_margin, gross_margin,
                   revenue_yoy_growth, pat_yoy_growth,
                   debt_to_equity, interest_coverage, current_ratio,
                   cfo_to_pat, fcf_to_pat, fcf_yield, earnings_yield, dividend_yield,
                   ev_to_ebitda, peg_ratio, pe_ratio, pb_ratio,
                   asset_turnover, cash_conversion_cycle
            FROM fundamental_features
            WHERE period_type = 'annual'
            ORDER BY company_id, period_end_date DESC
            """
        )
        ff_map = {r[0]: r[1:] for r in cur.fetchall()}

        # 5. Latest technical features
        cur.execute(
            """
            SELECT DISTINCT ON (company_id)
                   company_id, (feature_datetime AT TIME ZONE 'Asia/Kolkata')::date,
                   return_5d, return_20d, return_60d, rsi_14, drawdown_252d,
                   price_vs_ema50, price_vs_ema200, volatility_20d, volume_ratio_20d
            FROM technical_features
            WHERE timeframe = '1d'
            ORDER BY company_id, feature_datetime DESC
            """
        )
        tf_map = {r[0]: r[1:] for r in cur.fetchall()}

        # 6. Index memberships (NIF50, NIF500, NIFMID100, NIFSMA100, etc.)
        cur.execute(
            """
            SELECT ic.company_id, array_agg(DISTINCT i.index_symbol)
            FROM index_constituents ic
            JOIN market_indexes i ON i.index_id = ic.index_id
            WHERE ic.effective_to IS NULL
            GROUP BY ic.company_id
            """
        )
        idx_map = {r[0]: list(r[1] or []) for r in cur.fetchall()}

        # 7. Available sectors & index options
        cur.execute("SELECT DISTINCT sector_name FROM sectors WHERE sector_name IS NOT NULL ORDER BY 1")
        sectors = [r[0] for r in cur.fetchall()]
        cur.execute(
            """
            SELECT i.index_symbol, i.index_name, COUNT(*)
            FROM index_constituents ic
            JOIN market_indexes i ON i.index_id = ic.index_id
            WHERE ic.effective_to IS NULL
            GROUP BY 1, 2
            HAVING COUNT(*) >= 10
            ORDER BY COUNT(*) DESC, i.index_symbol
            """
        )
        indexes = [{"symbol": r[0], "name": r[1], "count": r[2]} for r in cur.fetchall()]

        lines = [("revenue", "", _revenue, "", ""), ("net_profit", "", _net_profit, "", ""), ("eps", "", lambda r: r.get("eps"), "", "")]
        rows: List[Dict[str, Any]] = []
        max_px_date = None
        for cid, sym, name, sec, ind in companies:
            q = quarters.get(cid, [])
            ttm = _ttm(q, lines) or {}
            prev = _ttm(q[:-4], lines) if len(q) >= 8 else None
            p_date, close = px.get(cid, (None, None))
            if p_date and (max_px_date is None or p_date > max_px_date):
                max_px_date = p_date
            shares = (q[-1].get("diluted_outstanding_shares") if q else None) or (eq_map.get(cid, (None, None))[1])
            equity = eq_map.get(cid, (None, None))[0]
            mcap = close * shares if close and shares else None
            ff = ff_map.get(cid)
            tf = tf_map.get(cid)

            pe = round(close / ttm["eps"], 2) if close and ttm.get("eps") and ttm["eps"] > 0 else (_num_val(ff[20], 2) if ff else None)
            pb = round(mcap / equity, 2) if mcap and equity and equity > 0 else (_num_val(ff[21], 2) if ff else None)

            rows.append({
                "company_id": cid,
                "symbol": sym,
                "name": name,
                "sector": sec,
                "industry": ind,
                "indexes": idx_map.get(cid, []),
                "price_date": p_date,
                "fy_end": ff[0] if ff else None,
                "market_cap_cr": None if mcap is None else round(mcap / CR, 0),
                "price": _num_val(close, 2),
                "pe": pe,
                "pb": pb,
                "ev_ebitda": _num_val(ff[18], 2) if ff else None,
                "peg": _num_val(ff[19], 2) if ff else None,
                "roe": _pct_val(ff[1]) if ff else None,
                "roce": _pct_val(ff[2]) if ff else None,
                "roa": _pct_val(ff[3]) if ff else None,
                "roic": _pct_val(ff[4]) if ff else None,
                "opm": _pct_val(ff[5]) if ff else None,
                "npm": _pct_val(ff[6]) if ff else None,
                "gross_margin": _pct_val(ff[7]) if ff else None,
                "sales_ttm_cr": _cr(ttm.get("revenue")),
                "profit_ttm_cr": _cr(ttm.get("net_profit")),
                "sales_growth_ttm": _growth(ttm.get("revenue"), prev.get("revenue")) if prev else None,
                "profit_growth_ttm": _growth(ttm.get("net_profit"), prev.get("net_profit")) if prev else None,
                "sales_growth_yoy": _pct_val(ff[8]) if ff else None,
                "profit_growth_yoy": _pct_val(ff[9]) if ff else None,
                "debt_to_equity": _num_val(ff[10], 2) if ff else None,
                "interest_coverage": _num_val(ff[11], 2) if ff else None,
                "current_ratio": _num_val(ff[12], 2) if ff else None,
                "cfo_to_pat": _num_val(ff[13], 2) if ff else None,
                "fcf_to_pat": _num_val(ff[14], 2) if ff else None,
                "fcf_yield": _pct_val(ff[15]) if ff else None,
                "earnings_yield": _pct_val(ff[16]) if ff else None,
                "dividend_yield": _pct_val(ff[17]) if ff else None,
                "asset_turnover": _num_val(ff[22], 2) if ff else None,
                "cash_conversion_cycle": _num_val(ff[23], 0) if ff else None,
                "return_5d": _pct_val(tf[1]) if tf else None,
                "return_20d": _pct_val(tf[2]) if tf else None,
                "return_60d": _pct_val(tf[3]) if tf else None,
                "rsi_14": _num_val(tf[4], 1) if tf else None,
                "from_52w_high": _pct_val(tf[5]) if tf else None,
                "price_vs_ema50": _pct_val(tf[6]) if tf else None,
                "price_vs_ema200": _pct_val(tf[7]) if tf else None,
                "volatility_20d": _pct_val(tf[8]) if tf else None,
                "volume_ratio_20d": _num_val(tf[9], 2) if tf else None,
            })

        return {
            "as_of": max_px_date,
            "total_universe": len(rows),
            "rows": rows,
            "sectors": sectors,
            "indexes": indexes,
        }
    finally:
        conn.close()


def _universe() -> Dict[str, Any]:
    with _LOCK:
        if _CACHE["data"] is not None and time.time() - _CACHE["t"] < 600:
            return _CACHE["data"]
        data = _load_universe()
        _CACHE.update(t=time.time(), data=data)
        return data


class ScreenerQueryRequest(BaseModel):
    query: str = Field("", description="Screener.in-style boolean formula")
    sector: Optional[str] = None
    index: Optional[str] = None
    search: Optional[str] = None
    sort_by: str = "market_cap_cr"
    sort_dir: str = Field("desc", pattern="^(asc|desc)$")
    limit: int = Field(100, ge=1, le=500)
    offset: int = Field(0, ge=0)


@router.get("/meta", summary="Available screener metrics, aliases, presets, sectors, and indexes")
def screener_meta():
    u = _universe()
    return _clean({
        "as_of": u["as_of"],
        "total_universe": u["total_universe"],
        "metrics": METRICS,
        "presets": PRESETS,
        "sectors": u["sectors"],
        "indexes": u["indexes"],
    })


@router.post("/query", summary="Run a Screener.in-style filter query over the stored universe")
def run_screener(req: ScreenerQueryRequest):
    u = _universe()
    try:
        pred = _compile_query(req.query)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))

    rows = u["rows"]
    if req.index:
        idx_u = req.index.upper()
        rows = [r for r in rows if idx_u in r["indexes"]]
    if req.sector:
        rows = [r for r in rows if r["sector"] == req.sector]
    if req.search:
        q = req.search.strip().lower()
        rows = [r for r in rows if q in r["symbol"].lower() or q in (r["name"] or "").lower()]

    matched = [r for r in rows if pred(r)]

    reverse = req.sort_dir == "desc"
    sort_key = req.sort_by
    if sort_key in ("symbol", "name", "sector"):
        matched.sort(key=lambda r: (r.get(sort_key) or ""), reverse=reverse)
    else:
        matched.sort(
            key=lambda r: (r.get(sort_key) is not None, r.get(sort_key) if r.get(sort_key) is not None else 0),
            reverse=reverse,
        )

    total_matched = len(matched)
    page = matched[req.offset : req.offset + req.limit]

    return _clean({
        "as_of": u["as_of"],
        "total_universe": u["total_universe"],
        "scoped_universe": len(rows),
        "matched": total_matched,
        "rows": page,
        "query": req.query,
    })
