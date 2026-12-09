"""
Point-in-time data access for the fundamental research report.

Everything here respects the filing-date rule in common.point_in_time: a
statement only exists once it was filed, and a price only once it traded.
"""

from datetime import date
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from backend.agents.common.point_in_time import availability_date, financials_available_sql

CRORE = 1e7


def _df(cur, sql: str, params) -> pd.DataFrame:
    cur.execute(sql, params)
    cols = [d[0] for d in cur.description]
    return pd.DataFrame(cur.fetchall(), columns=cols)


def load_quarterly_income(connection, company_ids: List[int], as_of: date) -> pd.DataFrame:
    cur = connection.cursor()
    try:
        df = _df(cur, f"""
            SELECT company_id, period_end, result_date, period_type, fiscal_year, fiscal_quarter, period_label,
                   revenue_from_operations, total_income, other_income, total_expenses, depreciation_and_amortisation,
                   finance_costs, profit_before_tax, tax_expense, eps, diluted_outstanding_shares
            FROM income_statement_preferred
            WHERE company_id = ANY(%s) AND period_type = 'quarterly' AND {financials_available_sql('period_end')}
            ORDER BY company_id, period_end
        """, (company_ids, as_of))
    finally:
        cur.close()
    for c in df.columns:
        if c not in ("company_id", "period_end", "result_date", "period_type", "fiscal_year", "fiscal_quarter", "period_label"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if not df.empty:
        df["pat"] = (df["profit_before_tax"] - df["tax_expense"].fillna(0)).fillna(df["eps"] * df["diluted_outstanding_shares"])
        df["revenue_from_operations"] = df["revenue_from_operations"].fillna(df["total_income"])
        df["ebitda"] = df["profit_before_tax"] + df["finance_costs"].fillna(0) + df["depreciation_and_amortisation"].fillna(0)
    return df


def load_daily_closes(connection, company_ids: List[int], as_of: date, start: Optional[date] = None) -> pd.DataFrame:
    cur = connection.cursor()
    try:
        sql = """
            SELECT company_id, (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date AS d, close_price::float AS close
            FROM price_history_clean
            WHERE company_id = ANY(%s) AND timeframe = '1d'
              AND (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date <= %s
        """
        params: list = [company_ids, as_of]
        if start is not None:
            sql += " AND (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date >= %s"
            params.append(start)
        return _df(cur, sql + " ORDER BY company_id, d", params)
    finally:
        cur.close()


def ttm_series(q: pd.DataFrame, cols=("eps", "pat", "ebitda", "revenue_from_operations")) -> pd.DataFrame:
    """
    Trailing-twelve-month sums per company, dated by availability (filing date),
    requiring four consecutive quarters (each about 3 months apart).
    """
    out = []
    for cid, g in q.groupby("company_id"):
        g = g.sort_values("period_end").reset_index(drop=True)
        ends = pd.to_datetime(g["period_end"])
        for i in range(3, len(g)):
            span = (ends.iloc[i] - ends.iloc[i - 3]).days
            if not 250 <= span <= 300:
                continue
            row = {"company_id": cid, "period_end": g.loc[i, "period_end"],
                   "available": availability_date(g.loc[i, "period_end"], g.loc[i, "result_date"], "quarterly"),
                   "shares": g.loc[i, "diluted_outstanding_shares"]}
            for c in cols:
                vals = g.loc[i - 3:i, c]
                row[f"{c}_ttm"] = float(vals.sum()) if vals.notna().all() else np.nan
            out.append(row)
    return pd.DataFrame(out)


def valuation_history(
    closes: pd.DataFrame, ttm: pd.DataFrame, annual_bal: pd.DataFrame, company_id: int,
) -> pd.DataFrame:
    """
    Month-end P/E and P/B for one company using only fundamentals filed by
    each month end. annual_bal needs period_end, result_date, total_equity.
    """
    px = closes[closes["company_id"] == company_id].copy()
    if px.empty:
        return pd.DataFrame()
    px["d"] = pd.to_datetime(px["d"])
    monthly = px.set_index("d")["close"].resample("ME").last().dropna()
    t = ttm[ttm["company_id"] == company_id].copy()
    t["available"] = pd.to_datetime(t["available"])
    eq = annual_bal.copy()
    if not eq.empty:
        eq["available"] = pd.to_datetime([
            availability_date(pe, rd, "annual") for pe, rd in zip(eq["period_end"], eq["result_date"])
        ])
    rows = []
    for m_end, price in monthly.items():
        known = t[t["available"] <= m_end]
        if known.empty:
            continue
        last = known.iloc[-1]
        pe = price / last["eps_ttm"] if last["eps_ttm"] and last["eps_ttm"] > 0 else np.nan
        pb = np.nan
        if not eq.empty and pd.notna(last["shares"]) and last["shares"] > 0:
            ek = eq[eq["available"] <= m_end]
            if not ek.empty and pd.notna(ek.iloc[-1]["total_equity"]) and ek.iloc[-1]["total_equity"] > 0:
                pb = price / (float(ek.iloc[-1]["total_equity"]) / float(last["shares"]))
        rows.append({"month": m_end.date(), "price": float(price), "pe": pe, "pb": pb})
    return pd.DataFrame(rows)


def peer_valuations(connection, company_ids: List[int], as_of: date) -> pd.DataFrame:
    """Current P/E, P/B, EV/EBITDA for a set of companies, point-in-time."""
    if not company_ids:
        return pd.DataFrame()
    q = load_quarterly_income(connection, company_ids, as_of)
    t = ttm_series(q)
    cur = connection.cursor()
    try:
        px = _df(cur, """
            SELECT DISTINCT ON (p.company_id) p.company_id, c.symbol, p.close_price::float AS price
            FROM price_history_clean p JOIN companies c ON c.company_id = p.company_id
            WHERE p.company_id = ANY(%s) AND p.timeframe = '1d'
              AND (p.candle_datetime AT TIME ZONE 'Asia/Kolkata')::date <= %s
            ORDER BY p.company_id, p.candle_datetime DESC
        """, (company_ids, as_of))
        bal = _df(cur, f"""
            SELECT DISTINCT ON (company_id) company_id,
                   COALESCE(total_equity, COALESCE(equity_capital, 0) + reserves)::float AS total_equity,
                   borrowings_current::float,
                   borrowings_noncurrent::float, cash_and_cash_equivalents::float, other_bank_balances::float,
                   current_investments::float
            FROM balance_sheet_preferred
            WHERE company_id = ANY(%s) AND {financials_available_sql('period_end')}
            ORDER BY company_id, period_end DESC
        """, (company_ids, as_of))
    finally:
        cur.close()
    if px.empty or t.empty:
        return pd.DataFrame()
    t["available"] = pd.to_datetime(t["available"])
    latest = t[t["available"] <= pd.Timestamp(as_of)].sort_values("period_end").groupby("company_id").tail(1)
    df = px.merge(latest, on="company_id", how="left").merge(bal, on="company_id", how="left")
    shares = df["shares"]
    mcap = df["price"] * shares
    debt = df[["borrowings_current", "borrowings_noncurrent"]].fillna(0).sum(axis=1)
    cash = df[["cash_and_cash_equivalents", "other_bank_balances", "current_investments"]].fillna(0).sum(axis=1)
    df["pe"] = np.where(df["eps_ttm"] > 0, df["price"] / df["eps_ttm"], np.nan)
    df["pb"] = np.where(df["total_equity"] > 0, mcap / df["total_equity"], np.nan)
    df["ev_ebitda"] = np.where(df["ebitda_ttm"] > 0, (mcap + debt - cash) / df["ebitda_ttm"], np.nan)
    df["market_cap_cr"] = mcap / CRORE
    return df[["company_id", "symbol", "price", "pe", "pb", "ev_ebitda", "market_cap_cr", "eps_ttm", "period_end"]]
