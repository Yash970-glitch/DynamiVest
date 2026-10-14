"""
Research-analyst style fundamental report.

Builds eight sections from point-in-time statements, prices and peers:
business quality, growth, margins, balance sheet, cash flow, valuation (vs
own history and vs peers), red flags, and an investment thesis with risks.

Every number is a Metric carrying its period and source table, and every
judgement (Signal) lists the metric keys it rests on, so a reader or the
explainer agent can trace each claim back to data. The report never makes a
buy/sell call; it states quality, growth, balance-sheet and valuation facts.
"""

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from backend.agents.fundamental.research_data import CRORE

# Cost of equity used for the implied-growth check (Rf ~7% + ERP 5.5%). Stated
# in the output; it is an assumption, not an estimate for this stock.
DEFAULT_COST_OF_EQUITY = 0.125


@dataclass
class Metric:
    key: str
    label: str
    value: Optional[float]
    unit: str  # '%', 'x', 'days', 'INR cr', 'INR', 'count'
    period: str
    source: str
    note: str = ""


@dataclass
class Signal:
    text: str
    polarity: str  # 'positive', 'negative', 'neutral'
    evidence: List[str]  # metric keys


@dataclass
class ReportSection:
    title: str
    assessment: str
    metrics: List[Metric] = field(default_factory=list)
    signals: List[Signal] = field(default_factory=list)
    table: List[Dict[str, Any]] = field(default_factory=list)  # per-year or per-quarter rows


@dataclass
class ResearchReport:
    symbol: str
    company_name: str
    as_of_date: str
    is_financial: bool
    sections: Dict[str, ReportSection]
    thesis: List[Signal]
    risks: List[Signal]
    monitorables: List[str]
    summary: str
    data_gaps: List[str]
    methodology_notes: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def metric_index(self) -> Dict[str, Metric]:
        return {m.key: m for s in self.sections.values() for m in s.metrics}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _f(v) -> Optional[float]:
    try:
        if v is None or pd.isna(v):
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _div(a, b) -> Optional[float]:
    a, b = _f(a), _f(b)
    if a is None or b is None or b == 0:
        return None
    return a / b


def _cagr(first, last, years: float) -> Optional[float]:
    first, last = _f(first), _f(last)
    if first is None or last is None or years <= 0 or first <= 0 or last <= 0:
        return None
    return (last / first) ** (1 / years) - 1


def _pct(v: Optional[float], digits: int = 1) -> str:
    return "n/a" if v is None else f"{v * 100:.{digits}f}%"


def _x(v: Optional[float], digits: int = 1) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}x"


def _fy(row) -> str:
    fy = row.get("fiscal_year")
    return f"FY{int(fy)}" if fy is not None and not pd.isna(fy) else str(row.get("period_end"))


def _src(table: str, row) -> str:
    return f"{table} {row.get('period_label') or _fy(row)} (period end {row.get('period_end')})"


def _annual_frame(inc: pd.DataFrame, bal: pd.DataFrame, cf: pd.DataFrame) -> pd.DataFrame:
    """One row per fiscal year with the line items the report needs (INR)."""
    if inc.empty:
        return pd.DataFrame()
    i = inc.copy()
    num = lambda df, c: pd.to_numeric(df[c], errors="coerce") if c in df.columns else pd.Series(np.nan, index=df.index)
    a = pd.DataFrame({
        "period_end": i["period_end"],
        "fiscal_year": i.get("fiscal_year"),
        "period_label": i.get("period_label"),
        "revenue": num(i, "revenue_from_operations"),
        "other_income": num(i, "other_income"),
        "pbt": num(i, "profit_before_tax"),
        "tax": num(i, "tax_expense"),
        "finance_costs": num(i, "finance_costs"),
        "dep": num(i, "depreciation_and_amortisation"),
        "employee": num(i, "employee_benefit_expense"),
        "materials": num(i, "cost_of_materials_consumed").fillna(0) + num(i, "purchases_of_stock_in_trade").fillna(0)
        + num(i, "changes_in_inventories").fillna(0),
        "eps": num(i, "eps"),
        "shares": num(i, "diluted_outstanding_shares"),
    })
    # Lenders in this feed report total income but no revenue/PBT lines: fall
    # back to total income and EPS x shares so growth and ROE still compute.
    a["revenue"] = a["revenue"].fillna(num(i, "total_income"))
    a["pat"] = (a["pbt"] - a["tax"].fillna(0)).fillna(a["eps"] * a["shares"])
    a["ebit"] = a["pbt"] + a["finance_costs"].fillna(0)
    a["ebitda"] = a["ebit"] + a["dep"].fillna(0)
    a["operating_ebitda"] = a["ebitda"] - a["other_income"].fillna(0)

    if not bal.empty:
        b = bal.copy()
        bcols = {
            "total_assets": "total_assets", "total_equity": "total_equity", "current_assets": "current_assets",
            "current_liabilities": "current_liabilities", "inventories": "inventories",
            "receivables": "trade_receivables_current", "payables": "trade_payables_current",
            "borrowings_current": "borrowings_current", "borrowings_noncurrent": "borrowings_noncurrent",
            "cash": "cash_and_cash_equivalents", "bank": "other_bank_balances",
            "current_investments": "current_investments", "intangibles": "intangible_assets",
            "ppe": "property_plant_equipment", "cwip": "capital_work_in_progress",
        }
        bb = pd.DataFrame({"period_end": b["period_end"], **{k: num(b, v) for k, v in bcols.items()}})
        # Lenders often report capital and reserves without a total_equity line
        bb["total_equity"] = bb["total_equity"].fillna(num(b, "equity_capital").fillna(0) + num(b, "reserves")) \
            if "reserves" in b.columns else bb["total_equity"]
        a = a.merge(bb, on="period_end", how="left")
    if not cf.empty:
        c = cf.copy()
        cc = pd.DataFrame({
            "period_end": c["period_end"],
            "cfo": num(c, "cash_flows_from_operating_activities"),
            "capex": (num(c, "purchase_of_fixed_intangible_assets").fillna(0)
                      .where(num(c, "purchase_of_fixed_intangible_assets").notna(),
                             num(c, "purchase_of_ppe").fillna(0) + num(c, "purchase_of_intangible_assets").fillna(0))).abs(),
            "dividends_paid": num(c, "dividends_paid_financing").abs(),
            "cfi": num(c, "cash_flows_from_investing_activities"),
            "cff": num(c, "cash_flows_from_financing_activities"),
        })
        a = a.merge(cc, on="period_end", how="left")
    for col in ("borrowings_current", "borrowings_noncurrent", "cash", "bank", "current_investments"):
        if col not in a.columns:
            a[col] = np.nan
    a["debt"] = a[["borrowings_current", "borrowings_noncurrent"]].fillna(0).sum(axis=1).where(
        a.get("total_equity", pd.Series(np.nan, index=a.index)).notna(), np.nan)
    a["cash_total"] = a[["cash", "bank", "current_investments"]].fillna(0).sum(axis=1)
    a["net_debt"] = a["debt"] - a["cash_total"]
    if "cfo" in a.columns:
        a["fcf"] = a["cfo"] - a["capex"].fillna(0)
    return a.sort_values("period_end").reset_index(drop=True)


# ---------------------------------------------------------------------------
# builder
# ---------------------------------------------------------------------------

class ResearchReportBuilder:
    def __init__(
        self,
        symbol: str,
        company_name: str,
        as_of: date,
        is_financial: bool,
        inc_a: pd.DataFrame,
        bal_a: pd.DataFrame,
        cf_a: pd.DataFrame,
        inc_q: pd.DataFrame,
        price: Optional[float],
        price_date: Optional[date],
        ttm: Optional[Dict[str, float]],
        valuation_hist: pd.DataFrame,
        peers: pd.DataFrame,
        forensics: Optional[Dict[str, Any]] = None,
        cost_of_equity: float = DEFAULT_COST_OF_EQUITY,
    ):
        self.symbol, self.company_name, self.as_of = symbol, company_name, as_of
        self.fin = is_financial
        self.a = _annual_frame(inc_a, bal_a, cf_a)
        self.q = inc_q.sort_values("period_end").reset_index(drop=True) if not inc_q.empty else inc_q
        self.price, self.price_date, self.ttm = price, price_date, ttm or {}
        self.vh, self.peers = valuation_hist, peers
        self.forensics = forensics or {}
        self.coe = cost_of_equity
        self.gaps: List[str] = []
        self.notes: List[str] = [
            "Statements are used only after filing: result date when known, otherwise period end + 60 days "
            "(annual) or + 45 days (quarterly).",
            "EBITDA = PBT + finance costs + depreciation (includes other income); operating EBITDA excludes other income.",
            "Amounts in INR crore (1 crore = 10 million).",
        ]

    # -- sections ------------------------------------------------------------

    def business_quality(self) -> ReportSection:
        a = self.a
        m, s, table = [], [], []
        if a.empty:
            return ReportSection("Business quality", "No annual statements available.")
        last = a.iloc[-1]
        last5 = a.tail(5)
        roe = [_div(r.pat, r.total_equity) for r in last5.itertuples()] if "total_equity" in a else []
        cap_emp = (last5["total_assets"] - last5["current_liabilities"]) if "total_assets" in a else pd.Series(dtype=float)
        roce = [_div(e, c) for e, c in zip(last5["ebit"], cap_emp)] if len(cap_emp) else []
        roe_v = [v for v in roe if v is not None]
        roce_v = [v for v in roce if v is not None]
        for r, re, rc in zip(last5.itertuples(), roe or [None] * len(last5), roce or [None] * len(last5)):
            table.append({"year": _fy(r._asdict()), "roe": re, "roce": rc,
                          "asset_turnover": _div(r.revenue, getattr(r, "total_assets", None))})
        src = f"income_statement + balance_sheet, {len(last5)} fiscal years to {_fy(last)}"
        m.append(Metric("roe_avg_5y", "Average ROE", float(np.mean(roe_v)) if roe_v else None, "%", f"{len(roe_v)}y avg", src))
        m.append(Metric("roe_latest", "ROE (latest year)", roe_v[-1] if roe_v else None, "%", _fy(last), src))
        m.append(Metric("roe_volatility", "ROE standard deviation", float(np.std(roe_v)) if len(roe_v) > 2 else None, "%", f"{len(roe_v)}y", src))
        if not self.fin:
            m.append(Metric("roce_avg_5y", "Average ROCE", float(np.mean(roce_v)) if roce_v else None, "%", f"{len(roce_v)}y avg", src))
            m.append(Metric("roce_min_5y", "Lowest ROCE", float(np.min(roce_v)) if roce_v else None, "%", f"{len(roce_v)}y", src))
            capex_cfo = _div(last5["capex"].sum(), last5["cfo"].sum()) if "cfo" in a else None
            m.append(Metric("reinvestment_rate", "Capex / operating cash flow", capex_cfo, "%", f"{len(last5)}y sum", "cash_flow_statement"))
        else:
            roa = [_div(r.pat, r.total_assets) for r in last5.itertuples()] if "total_assets" in a else []
            roa_v = [v for v in roa if v is not None]
            m.append(Metric("roa_avg_5y", "Average ROA", float(np.mean(roa_v)) if roa_v else None, "%", f"{len(roa_v)}y avg", src))
            m.append(Metric("leverage_assets_equity", "Assets / equity", _div(last.get("total_assets"), last.get("total_equity")), "x", _fy(last), _src("balance_sheet", last)))
            self.gaps.append("Bank metrics (NIM, GNPA/NNPA, CASA, capital adequacy) are not in the data source.")

        hurdle = 0.15
        mi = {x.key: x.value for x in m}
        ret_key = "roe_avg_5y" if self.fin else "roce_avg_5y"
        ret = mi.get(ret_key)
        if ret is not None:
            if ret >= (0.15 if self.fin else 0.20):
                s.append(Signal(f"High returns on capital: {ret_key.split('_')[0].upper()} averaged {_pct(ret)} over five years.", "positive", [ret_key]))
            elif ret < (0.10 if self.fin else 0.12):
                s.append(Signal(f"Returns on capital are below a typical cost of capital ({_pct(ret)} average).", "negative", [ret_key]))
        if mi.get("roe_volatility") is not None and mi.get("roe_avg_5y"):
            cv = mi["roe_volatility"] / max(abs(mi["roe_avg_5y"]), 1e-6)
            if cv < 0.15:
                s.append(Signal("Returns have been stable year to year, a sign of a durable franchise.", "positive", ["roe_volatility", "roe_avg_5y"]))
            elif cv > 0.5:
                s.append(Signal("Returns swing widely year to year, so the business is cyclical or volatile.", "negative", ["roe_volatility", "roe_avg_5y"]))
        if not self.fin and mi.get("reinvestment_rate") is not None:
            rr = mi["reinvestment_rate"]
            if rr < 0.3 and (ret or 0) >= 0.2:
                s.append(Signal("Earns high returns while reinvesting little cash: capital-light model.", "positive", ["reinvestment_rate", ret_key]))
            elif rr > 0.9:
                s.append(Signal("Capex consumes most operating cash flow.", "negative", ["reinvestment_rate"]))
        verdict = (
            "High-quality, high-return business" if ret is not None and ret >= (0.15 if self.fin else 0.20)
            else "Adequate returns" if ret is not None and ret >= (0.10 if self.fin else 0.12)
            else "Low returns on capital" if ret is not None else "Insufficient data"
        )
        return ReportSection("Business quality", verdict, m, s, table)

    def growth(self) -> ReportSection:
        a, q = self.a, self.q
        m, s, table = [], [], []
        if a.empty:
            return ReportSection("Growth", "No annual statements available.")
        last = a.iloc[-1]
        for col, label in (("revenue", "Revenue"), ("pat", "Net profit"), ("eps", "EPS")) + (() if self.fin else (("ebitda", "EBITDA"),)):
            for yrs in (3, 5):
                if len(a) > yrs:
                    first = a.iloc[-1 - yrs]
                    m.append(Metric(f"{col}_cagr_{yrs}y", f"{label} CAGR {yrs}y", _cagr(first[col], last[col], yrs), "%",
                                    f"{_fy(first)}-{_fy(last)}", "income_statement (annual)"))
        if len(a) >= 2:
            m.append(Metric("revenue_yoy", "Revenue growth (latest year)", _div(last["revenue"] - a.iloc[-2]["revenue"], a.iloc[-2]["revenue"]),
                            "%", _fy(last), _src("income_statement", last)))
        yoy = a["revenue"].pct_change()
        pos_years = int((yoy.dropna() > 0).sum())
        m.append(Metric("revenue_growth_years", "Years of revenue growth", pos_years, "count", f"of last {int(yoy.notna().sum())}", "income_statement (annual)"))
        for r in a.tail(6).itertuples():
            table.append({"year": _fy(r._asdict()), "revenue_cr": _f(r.revenue / CRORE), "pat_cr": _f(r.pat / CRORE),
                          "eps": _f(r.eps)})

        # Quarterly momentum: last quarter vs same quarter a year earlier
        if not q.empty and len(q) >= 5:
            lq = q.iloc[-1]
            ends = pd.to_datetime(q["period_end"])
            prior = q[(ends - pd.Timestamp(lq["period_end"]) + pd.Timedelta(days=365)).abs() <= pd.Timedelta(days=20)]
            if not prior.empty:
                pq = prior.iloc[-1]
                m.append(Metric("revenue_yoy_latest_q", "Revenue growth, latest quarter YoY",
                                _div(lq["revenue_from_operations"] - pq["revenue_from_operations"], pq["revenue_from_operations"]),
                                "%", str(lq.get("period_label") or lq["period_end"]), "income_statement (quarterly)"))
                m.append(Metric("pat_yoy_latest_q", "Net profit growth, latest quarter YoY",
                                _div(lq["pat"] - pq["pat"], abs(pq["pat"])) if _f(pq["pat"]) else None,
                                "%", str(lq.get("period_label") or lq["period_end"]), "income_statement (quarterly)"))

        mi = {x.key: x.value for x in m}
        r5 = mi.get("revenue_cagr_5y") or mi.get("revenue_cagr_3y")
        e5 = mi.get("eps_cagr_5y") or mi.get("eps_cagr_3y")
        if r5 is not None:
            if r5 >= 0.15:
                s.append(Signal(f"Revenue compounded at {_pct(r5)} a year.", "positive", ["revenue_cagr_5y" if mi.get("revenue_cagr_5y") is not None else "revenue_cagr_3y"]))
            elif r5 < 0.05:
                s.append(Signal(f"Revenue growth has been slow ({_pct(r5)} a year).", "negative", ["revenue_cagr_5y" if mi.get("revenue_cagr_5y") is not None else "revenue_cagr_3y"]))
        if r5 is not None and e5 is not None:
            if e5 > r5 + 0.03:
                s.append(Signal("EPS grew faster than revenue: margins or buybacks added leverage.", "positive", ["eps_cagr_5y", "revenue_cagr_5y"]))
            elif e5 < r5 - 0.05:
                s.append(Signal("EPS lagged revenue: margins compressed or shares were issued.", "negative", ["eps_cagr_5y", "revenue_cagr_5y"]))
        lqg = mi.get("revenue_yoy_latest_q")
        if lqg is not None and r5 is not None:
            if lqg < r5 - 0.07:
                s.append(Signal(f"Growth is slowing: latest quarter revenue {_pct(lqg)} YoY vs {_pct(r5)} long-run.", "negative", ["revenue_yoy_latest_q"]))
            elif lqg > r5 + 0.07:
                s.append(Signal(f"Growth is accelerating: latest quarter revenue {_pct(lqg)} YoY.", "positive", ["revenue_yoy_latest_q"]))
        verdict = ("Strong grower" if r5 is not None and r5 >= 0.15 else
                   "Moderate grower" if r5 is not None and r5 >= 0.07 else
                   "Low growth" if r5 is not None else "Insufficient history")
        return ReportSection("Growth", verdict, m, s, table)

    def margins(self) -> ReportSection:
        a = self.a
        m, s, table = [], [], []
        if a.empty:
            return ReportSection("Margins", "No annual statements available.")
        a = a.assign(ebitda_margin=a["operating_ebitda"] / a["revenue"], pat_margin=a["pat"] / a["revenue"],
                     employee_pct=a["employee"] / a["revenue"])
        last = a.iloc[-1]
        prior3 = a.iloc[-4:-1] if len(a) >= 4 else a.iloc[:-1]
        for r in a.tail(6).itertuples():
            table.append({"year": _fy(r._asdict()), "operating_ebitda_margin": _f(r.ebitda_margin),
                          "pat_margin": _f(r.pat_margin), "employee_cost_pct": _f(r.employee_pct)})
        if not self.fin:
            m.append(Metric("ebitda_margin_latest", "Operating EBITDA margin", _f(last["ebitda_margin"]), "%", _fy(last), _src("income_statement", last)))
            m.append(Metric("ebitda_margin_3y_avg", "Operating EBITDA margin, prior 3y avg", _f(prior3["ebitda_margin"].mean()), "%", "3y avg", "income_statement (annual)"))
            m.append(Metric("ebitda_margin_volatility", "EBITDA margin std dev", _f(a.tail(5)["ebitda_margin"].std()), "%", "5y", "income_statement (annual)"))
        m.append(Metric("pat_margin_latest", "Net margin", _f(last["pat_margin"]), "%", _fy(last), _src("income_statement", last)))
        m.append(Metric("pat_margin_3y_avg", "Net margin, prior 3y avg", _f(prior3["pat_margin"].mean()), "%", "3y avg", "income_statement (annual)"))
        oi_share = _div(last["other_income"], last["pbt"])
        m.append(Metric("other_income_share_pbt", "Other income / PBT", oi_share, "%", _fy(last), _src("income_statement", last)))

        mi = {x.key: x.value for x in m}
        cur, avg = (mi.get("ebitda_margin_latest"), mi.get("ebitda_margin_3y_avg")) if not self.fin else (mi.get("pat_margin_latest"), mi.get("pat_margin_3y_avg"))
        keys = ["ebitda_margin_latest", "ebitda_margin_3y_avg"] if not self.fin else ["pat_margin_latest", "pat_margin_3y_avg"]
        verdict = "Stable margins"
        if cur is not None and avg is not None:
            diff = cur - avg
            if diff <= -0.02:
                verdict = "Margins contracting"
                s.append(Signal(f"Margin fell {abs(diff) * 100:.1f} pts below its 3-year average.", "negative", keys))
            elif diff >= 0.02:
                verdict = "Margins expanding"
                s.append(Signal(f"Margin rose {diff * 100:.1f} pts above its 3-year average.", "positive", keys))
        if oi_share is not None and oi_share > 0.25:
            s.append(Signal(f"Other income is {_pct(oi_share)} of pre-tax profit, so core earnings are lower than reported.", "negative", ["other_income_share_pbt"]))
        return ReportSection("Margins", verdict, m, s, table)

    def balance_sheet(self) -> ReportSection:
        a = self.a
        m, s, table = [], [], []
        if a.empty or "total_equity" not in a:
            self.gaps.append("Balance sheet not available.")
            return ReportSection("Balance sheet", "Balance sheet not available.")
        last = a.iloc[-1]
        src = _src("balance_sheet", last)
        m.append(Metric("debt_to_equity", "Debt / equity", _div(last["debt"], last["total_equity"]), "x", _fy(last), src))
        if not self.fin:
            m.append(Metric("net_debt_cr", "Net debt (negative = net cash)", _f(last["net_debt"] / CRORE), "INR cr", _fy(last), src))
            m.append(Metric("net_debt_to_ebitda", "Net debt / EBITDA", _div(last["net_debt"], last["ebitda"]), "x", _fy(last), src))
            m.append(Metric("interest_coverage", "EBIT / interest", _div(last["ebit"], last["finance_costs"]) if _f(last["finance_costs"]) else None, "x", _fy(last), _src("income_statement", last)))
            m.append(Metric("current_ratio", "Current ratio", _div(last.get("current_assets"), last.get("current_liabilities")), "x", _fy(last), src))
            for r in a.tail(5).itertuples():
                rev = r.revenue
                table.append({
                    "year": _fy(r._asdict()),
                    "receivable_days": _f(_div(getattr(r, "receivables", None), rev) * 365) if _div(getattr(r, "receivables", None), rev) is not None else None,
                    "inventory_days": _f(_div(getattr(r, "inventories", None), rev) * 365) if _div(getattr(r, "inventories", None), rev) is not None else None,
                    "payable_days": _f(_div(getattr(r, "payables", None), rev) * 365) if _div(getattr(r, "payables", None), rev) is not None else None,
                    "debt_to_equity": _div(r.debt, r.total_equity),
                })
            if len(table) >= 2 and table[-1]["receivable_days"] is not None and table[0]["receivable_days"]:
                m.append(Metric("receivable_days_change", "Change in receivable days", table[-1]["receivable_days"] - table[0]["receivable_days"],
                                "days", f"{table[0]['year']}-{table[-1]['year']}", "balance_sheet + income_statement"))
            m.append(Metric("intangibles_share_assets", "Intangibles / total assets", _div(last.get("intangibles"), last.get("total_assets")), "%", _fy(last), src))
        if len(a) >= 4:
            first = a.iloc[-4]
            m.append(Metric("debt_growth_3y", "Debt growth 3y (total)", _div(last["debt"] - first["debt"], first["debt"]) if _f(first["debt"]) else None, "%", f"{_fy(first)}-{_fy(last)}", "balance_sheet"))
            m.append(Metric("share_count_change_3y", "Share count change 3y", _div(last["shares"] - first["shares"], first["shares"]), "%", f"{_fy(first)}-{_fy(last)}", "income_statement (diluted shares)"))

        mi = {x.key: x.value for x in m}
        verdict = "Moderate leverage"
        if self.fin:
            lev = _div(last.get("total_assets"), last.get("total_equity"))
            verdict = "Leverage typical of a lender" if lev is not None and lev < 12 else "Highly levered lender" if lev else "n/a"
        else:
            nd, ic = mi.get("net_debt_cr"), mi.get("interest_coverage")
            if nd is not None and nd <= 0:
                verdict = "Net cash balance sheet"
                s.append(Signal(f"Net cash of INR {abs(nd):,.0f} cr.", "positive", ["net_debt_cr"]))
            elif mi.get("net_debt_to_ebitda") is not None and mi["net_debt_to_ebitda"] > 3:
                verdict = "Stretched balance sheet"
                s.append(Signal(f"Net debt is {_x(mi['net_debt_to_ebitda'])} EBITDA.", "negative", ["net_debt_to_ebitda"]))
            if ic is not None and ic < 3:
                s.append(Signal(f"Interest cover is thin at {_x(ic)}.", "negative", ["interest_coverage"]))
            if mi.get("receivable_days_change") is not None and mi["receivable_days_change"] > 15:
                s.append(Signal(f"Receivable days rose by {mi['receivable_days_change']:.0f}: customers are paying slower.", "negative", ["receivable_days_change"]))
        if mi.get("share_count_change_3y") is not None and mi["share_count_change_3y"] > 0.05:
            s.append(Signal(f"Share count rose {_pct(mi['share_count_change_3y'])} in three years (dilution).", "negative", ["share_count_change_3y"]))
        elif mi.get("share_count_change_3y") is not None and mi["share_count_change_3y"] < -0.01:
            s.append(Signal(f"Share count fell {_pct(abs(mi['share_count_change_3y']))} in three years (buybacks).", "positive", ["share_count_change_3y"]))
        return ReportSection("Balance sheet", verdict, m, s, table)

    def cash_flow(self) -> ReportSection:
        a = self.a
        m, s, table = [], [], []
        if a.empty or "cfo" not in a:
            self.gaps.append("Cash flow statement not available.")
            return ReportSection("Cash flow", "Cash flow statement not available.")
        if self.fin:
            self.notes.append("Operating cash flow of lenders mixes loan growth with earnings, so cash-conversion tests are skipped.")
            return ReportSection("Cash flow", "Not meaningful for lenders (loan book growth flows through operating cash flow).")
        last5 = a.tail(5).dropna(subset=["cfo"])
        if last5.empty:
            self.gaps.append("No operating cash flow reported in the last five years.")
            return ReportSection("Cash flow", "Cash flow data not available.")
        cfo_pat = _div(last5["cfo"].sum(), last5["pat"].sum())
        m.append(Metric("cfo_to_pat_5y", "Operating cash flow / net profit (cumulative)", cfo_pat, "x", f"{len(last5)}y", "cash_flow_statement + income_statement"))
        m.append(Metric("fcf_cum_5y_cr", "Free cash flow, cumulative", _f(last5["fcf"].sum() / CRORE), "INR cr", f"{len(last5)}y", "cash_flow_statement (CFO - capex)"))
        m.append(Metric("fcf_margin_latest", "FCF margin", _div(a.iloc[-1]["fcf"], a.iloc[-1]["revenue"]), "%", _fy(a.iloc[-1]), _src("cash_flow_statement", a.iloc[-1])))
        neg_fcf_years = int((last5["fcf"] < 0).sum())
        m.append(Metric("negative_fcf_years", "Years of negative FCF", neg_fcf_years, "count", f"of last {len(last5)}", "cash_flow_statement"))
        payout = _div(last5["dividends_paid"].sum(), last5["fcf"].sum()) if last5["fcf"].sum() > 0 else None
        m.append(Metric("dividends_to_fcf_5y", "Dividends / FCF (cumulative)", payout, "%", f"{len(last5)}y", "cash_flow_statement"))
        for r in last5.itertuples():
            table.append({"year": _fy(r._asdict()), "cfo_cr": _f(r.cfo / CRORE), "capex_cr": _f(r.capex / CRORE),
                          "fcf_cr": _f(r.fcf / CRORE), "pat_cr": _f(r.pat / CRORE)})
        verdict = "Strong cash conversion" if cfo_pat is not None and cfo_pat >= 0.9 else "Weak cash conversion" if cfo_pat is not None and cfo_pat < 0.7 else "Adequate cash conversion"
        if cfo_pat is not None:
            if cfo_pat >= 0.9:
                s.append(Signal(f"Profits turn into cash: operating cash flow was {_x(cfo_pat, 2)} net profit over five years.", "positive", ["cfo_to_pat_5y"]))
            elif cfo_pat < 0.7:
                s.append(Signal(f"Only {_x(cfo_pat, 2)} of profit converted to operating cash over five years.", "negative", ["cfo_to_pat_5y"]))
        if neg_fcf_years >= 3:
            s.append(Signal(f"Free cash flow was negative in {neg_fcf_years} of the last {len(last5)} years.", "negative", ["negative_fcf_years"]))
        if payout is not None and payout > 1.1:
            s.append(Signal("Dividends exceeded free cash flow, which is not sustainable without borrowing.", "negative", ["dividends_to_fcf_5y"]))
        return ReportSection("Cash flow", verdict, m, s, table)

    def valuation(self) -> ReportSection:
        m, s, table = [], [], []
        price = self.price
        ttm = self.ttm
        if price is None:
            self.gaps.append("No price available for valuation.")
            return ReportSection("Valuation", "No price available.")
        psrc = f"price_history_clean close on {self.price_date}"
        tsrc = f"income_statement quarterly TTM to {ttm.get('period_end')}" if ttm else "n/a"
        pe = _div(price, ttm.get("eps_ttm")) if ttm.get("eps_ttm") and ttm["eps_ttm"] > 0 else None
        m.append(Metric("price", "Share price", price, "INR", str(self.price_date), psrc))
        m.append(Metric("pe_ttm", "P/E (trailing 12m)", pe, "x", str(ttm.get("period_end")), f"{psrc}; {tsrc}"))
        last = self.a.iloc[-1] if not self.a.empty else None
        if last is not None and _f(ttm.get("shares")) and _f(last.get("total_equity")):
            bvps = last["total_equity"] / ttm["shares"]
            m.append(Metric("pb", "P/B", _div(price, bvps), "x", _fy(last), f"{psrc}; balance_sheet {_fy(last)}"))
        if not self.fin and last is not None and ttm.get("ebitda_ttm") and ttm["ebitda_ttm"] > 0 and _f(ttm.get("shares")):
            ev = price * ttm["shares"] + (_f(last["net_debt"]) or 0)
            m.append(Metric("ev_ebitda_ttm", "EV / EBITDA (TTM)", ev / ttm["ebitda_ttm"], "x", str(ttm.get("period_end")), f"{psrc}; {tsrc}; balance_sheet"))
            if "fcf" in self.a and _f(last["fcf"]) is not None:
                m.append(Metric("fcf_yield", "FCF yield", _div(last["fcf"], price * ttm["shares"]), "%", _fy(last), f"{psrc}; cash_flow_statement"))
        if pe:
            ey = 1 / pe
            m.append(Metric("earnings_yield", "Earnings yield", ey, "%", str(ttm.get("period_end")), "1 / P/E"))
            m.append(Metric("implied_growth", "Perpetual growth implied by P/E", self.coe - ey, "%", "assumption",
                            f"cost of equity {self.coe:.1%} - earnings yield (Gordon growth, full payout)",
                            note="Assumes all earnings are paid out; a rough check, not a valuation."))

        # vs own history
        vh = self.vh
        if vh is not None and not vh.empty:
            for col, key in (("pe", "pe"), ("pb", "pb")):
                hist = vh[col].dropna()
                cur = next((x.value for x in m if x.key == ("pe_ttm" if col == "pe" else "pb")), None)
                if len(hist) >= 12 and cur is not None:
                    m.append(Metric(f"{key}_hist_median", f"{col.upper()} median, own history", float(hist.median()), "x",
                                    f"{vh['month'].iloc[0]} to {vh['month'].iloc[-1]} (monthly)", "price_history_clean + filed statements"))
                    m.append(Metric(f"{key}_hist_percentile", f"Current {col.upper()} percentile vs own history", float((hist < cur).mean()), "%",
                                    f"{len(hist)} months", "price_history_clean + filed statements"))
            table = [{"month": str(r.month), "pe": _f(r.pe), "pb": _f(r.pb)} for r in vh.tail(60).itertuples()]
        else:
            self.gaps.append("Not enough filed quarters to build valuation history.")

        # vs peers
        if self.peers is not None and not self.peers.empty:
            peer = self.peers[self.peers["symbol"] != self.symbol]
            col = "pb" if self.fin else "pe"
            vals = peer[col].dropna()
            vals = vals[(vals > 0) & (vals < 300)]
            if len(vals) >= 3:
                m.append(Metric(f"{col}_peer_median", f"Peer median {col.upper()}", float(vals.median()), "x",
                                f"{len(vals)} peers, {self.as_of}", "peer price_history_clean + filed statements"))
            if not self.fin:
                ev = peer["ev_ebitda"].dropna()
                ev = ev[(ev > 0) & (ev < 200)]
                if len(ev) >= 3:
                    m.append(Metric("ev_ebitda_peer_median", "Peer median EV/EBITDA", float(ev.median()), "x", f"{len(ev)} peers", "peers"))

        mi = {x.key: x.value for x in m}
        primary = "pb" if self.fin else "pe"
        cur = mi.get("pb" if self.fin else "pe_ttm")
        pct = mi.get(f"{primary}_hist_percentile")
        peer_med = mi.get(f"{primary}_peer_median")
        cur_key = "pb" if self.fin else "pe_ttm"
        vs_hist = vs_peer = None
        if pct is not None:
            vs_hist = "rich" if pct >= 0.8 else "cheap" if pct <= 0.2 else "in line"
            s.append(Signal(f"{primary.upper()} of {_x(cur)} sits at the {pct * 100:.0f}th percentile of its own history "
                            f"(median {_x(mi.get(f'{primary}_hist_median'))}).",
                            "negative" if vs_hist == "rich" else "positive" if vs_hist == "cheap" else "neutral",
                            [cur_key, f"{primary}_hist_percentile", f"{primary}_hist_median"]))
        if peer_med is not None and cur is not None:
            prem = cur / peer_med - 1
            vs_peer = "premium" if prem > 0.2 else "discount" if prem < -0.2 else "in line"
            s.append(Signal(f"Trades at a {abs(prem) * 100:.0f}% {'premium' if prem > 0 else 'discount'} to the peer median {primary.upper()} ({_x(peer_med)}).",
                            "neutral", [cur_key, f"{primary}_peer_median"]))
        if mi.get("implied_growth") is not None:
            s.append(Signal(f"At a {self.coe:.1%} cost of equity, the P/E implies about {_pct(mi['implied_growth'])} perpetual earnings growth.",
                            "neutral", ["implied_growth", "earnings_yield"]))
        verdict = f"{'Expensive' if vs_hist == 'rich' else 'Cheap' if vs_hist == 'cheap' else 'Fair'} vs own history" if vs_hist else "History unavailable"
        if vs_peer:
            verdict += f"; {vs_peer} vs peers"
        return ReportSection("Valuation", verdict, m, s, table)

    def red_flags(self, sections: Dict[str, ReportSection]) -> ReportSection:
        flags: List[Signal] = []
        f = self.forensics
        pio = (f.get("piotroski") or {}).get("total_score")
        sloan = f.get("sloan_accrual_ratio")
        m = []
        if pio is not None:
            m.append(Metric("piotroski_f_score", "Piotroski F-score", float(pio), "count", "latest", "fundamental forensics"))
            if pio <= 3:
                flags.append(Signal(f"Piotroski F-score is weak ({pio}/9).", "negative", ["piotroski_f_score"]))
        if sloan is not None:
            m.append(Metric("sloan_accrual_ratio", "Sloan accrual ratio", float(sloan), "%", "latest", "fundamental forensics"))
            if sloan > 0.10:
                flags.append(Signal(f"High accruals ({_pct(sloan)} of assets): earnings lean on non-cash items.", "negative", ["sloan_accrual_ratio"]))
        forensic_flags = list(f.get("red_flags") or [])
        if forensic_flags:
            m.append(Metric("forensic_red_flags", "Forensic accounting flags", float(len(forensic_flags)), "count",
                            "latest", "fundamental forensics: " + "; ".join(forensic_flags)[:300]))
        for w in forensic_flags[:5]:
            flags.append(Signal(str(w), "negative", ["forensic_red_flags"]))
        for sec in sections.values():
            for sig in sec.signals:
                if sig.polarity == "negative" and any(k in sig.text.lower() for k in ("dilution", "accrual", "receivable", "dividends exceeded", "other income", "only", "negative in", "thin")):
                    flags.append(sig)
        self.gaps.append("Promoter pledging, related-party transactions and auditor remarks are not in the data source.")
        verdict = "No major red flags in the available data" if not flags else f"{len(flags)} item(s) to investigate"
        return ReportSection("Red flags", verdict, m, flags)

    # -- assemble -------------------------------------------------------------

    def build(self) -> ResearchReport:
        sections = {
            "business_quality": self.business_quality(),
            "growth": self.growth(),
            "margins": self.margins(),
            "balance_sheet": self.balance_sheet(),
            "cash_flow": self.cash_flow(),
            "valuation": self.valuation(),
        }
        sections["red_flags"] = self.red_flags(sections)

        positives = [s for k, sec in sections.items() if k != "red_flags" for s in sec.signals if s.polarity == "positive"]
        negatives = [s for k, sec in sections.items() if k != "red_flags" for s in sec.signals if s.polarity == "negative"]
        val_neg = [s for s in sections["valuation"].signals if s.polarity == "negative"]
        risks = negatives + [s for s in val_neg if s not in negatives]

        monitor = ["Quarterly revenue and profit growth versus the multi-year trend."]
        if not self.fin:
            monitor.append("Operating margin versus its 3-year average.")
            monitor.append("Operating cash flow relative to reported profit.")
        else:
            monitor.append("Asset quality and credit costs (not available in this data source).")
        monitor.append("Valuation percentile versus own history as the price moves.")

        def _a(key):
            return sections[key].assessment.rstrip(".").lower()

        summary = (
            f"{self.company_name}: {_a('business_quality')}; {_a('growth')}; {_a('margins')}; "
            f"{_a('balance_sheet')}; {_a('cash_flow')}. Valuation: {_a('valuation')}. "
            f"{len(positives)} supporting and {len(risks)} risk points, {len(sections['red_flags'].signals)} red flag(s)."
        )
        return ResearchReport(
            symbol=self.symbol,
            company_name=self.company_name,
            as_of_date=str(self.as_of),
            is_financial=self.fin,
            sections=sections,
            thesis=positives,
            risks=risks,
            monitorables=monitor,
            summary=summary,
            data_gaps=sorted(set(self.gaps)),
            methodology_notes=self.notes,
        )
