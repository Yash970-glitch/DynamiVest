"""Tests for the research-analyst fundamental report (synthetic statements)."""

import unittest
from datetime import date

import numpy as np
import pandas as pd

from backend.agents.fundamental.research_data import ttm_series, valuation_history
from backend.agents.fundamental.research_report import ResearchReportBuilder

CR = 1e7


def _annual(years=6, rev0=1000, growth=0.15, margin=0.2, debt=0.0, cfo_ratio=1.0):
    inc, bal, cf = [], [], []
    for k in range(years):
        fy = 2020 + k
        pe = date(fy, 3, 31)
        rev = rev0 * (1 + growth) ** k * CR
        pbt = rev * margin / 0.75
        tax = pbt * 0.25
        pat = pbt - tax
        shares = 1e8
        inc.append({"period_end": pe, "result_date": pe, "fiscal_year": fy, "period_label": f"FY{fy}",
                    "revenue_from_operations": rev, "other_income": 0.01 * rev, "profit_before_tax": pbt,
                    "tax_expense": tax, "finance_costs": 0.01 * rev, "depreciation_and_amortisation": 0.03 * rev,
                    "employee_benefit_expense": 0.3 * rev, "eps": pat / shares, "diluted_outstanding_shares": shares})
        bal.append({"period_end": pe, "result_date": pe, "total_assets": 2 * rev, "total_equity": 1.2 * rev,
                    "current_assets": 0.8 * rev, "current_liabilities": 0.4 * rev, "trade_receivables_current": 0.2 * rev,
                    "inventories": 0.1 * rev, "trade_payables_current": 0.1 * rev, "borrowings_current": debt * rev,
                    "borrowings_noncurrent": 0.0, "cash_and_cash_equivalents": 0.1 * rev, "intangible_assets": 0.0})
        cf.append({"period_end": pe, "cash_flows_from_operating_activities": cfo_ratio * pat,
                   "purchase_of_fixed_intangible_assets": -0.05 * rev, "dividends_paid_financing": -0.3 * pat})
    return pd.DataFrame(inc), pd.DataFrame(bal), pd.DataFrame(cf)


def _build(**kw):
    inc, bal, cf = _annual(**{k: v for k, v in kw.items() if k in ("growth", "margin", "debt", "cfo_ratio")})
    return ResearchReportBuilder(
        symbol="TEST", company_name="Test Ltd", as_of=date(2026, 6, 1), is_financial=False,
        inc_a=inc, bal_a=bal, cf_a=cf, inc_q=pd.DataFrame(), price=kw.get("price", 500.0),
        price_date=date(2026, 5, 29), ttm=kw.get("ttm", {"eps_ttm": 25.0, "ebitda_ttm": 4e10, "shares": 1e8, "period_end": "2026-03-31"}),
        valuation_hist=kw.get("vh", pd.DataFrame()), peers=kw.get("peers", pd.DataFrame()),
    ).build()


class TestResearchReport(unittest.TestCase):
    def test_all_sections_present(self):
        r = _build()
        self.assertEqual(set(r.sections), {"business_quality", "growth", "margins", "balance_sheet",
                                           "cash_flow", "valuation", "red_flags"})

    def test_growth_cagr(self):
        r = _build(growth=0.18)
        m = {x.key: x.value for x in r.sections["growth"].metrics}
        self.assertAlmostEqual(m["revenue_cagr_5y"], 0.18, places=6)
        self.assertEqual(r.sections["growth"].assessment, "Strong grower")

    def test_every_signal_cites_existing_metrics(self):
        r = _build(debt=2.0, cfo_ratio=0.5)
        idx = r.metric_index()
        for sec in r.sections.values():
            for sig in sec.signals:
                for key in sig.evidence:
                    self.assertIn(key, idx, f"{sig.text} cites missing {key}")

    def test_weak_cash_conversion_flagged(self):
        r = _build(cfo_ratio=0.5)
        self.assertEqual(r.sections["cash_flow"].assessment, "Weak cash conversion")
        self.assertTrue(any("converted" in s.text for s in r.risks))

    def test_net_cash_positive_signal(self):
        r = _build(debt=0.0)
        self.assertEqual(r.sections["balance_sheet"].assessment, "Net cash balance sheet")

    def test_valuation_vs_history_and_peers(self):
        vh = pd.DataFrame({"month": pd.date_range("2022-01-31", periods=36, freq="ME").date,
                           "price": 1.0, "pe": np.linspace(10, 40, 36), "pb": np.linspace(2, 6, 36)})
        peers = pd.DataFrame({"symbol": ["A", "B", "C", "D"], "pe": [10.0, 12.0, 14.0, 16.0], "ev_ebitda": [8.0, 9, 10, 11]})
        r = _build(vh=vh, peers=peers)  # P/E = 500 / 25 = 20
        m = {x.key: x.value for x in r.sections["valuation"].metrics}
        self.assertAlmostEqual(m["pe_ttm"], 20.0)
        self.assertAlmostEqual(m["pe_peer_median"], 13.0)
        self.assertTrue(0.3 < m["pe_hist_percentile"] < 0.4)
        self.assertIn("premium", r.sections["valuation"].assessment)


class TestResearchData(unittest.TestCase):
    def test_ttm_requires_four_consecutive_quarters_and_uses_filing_lag(self):
        ends = [date(2024, 3, 31), date(2024, 6, 30), date(2024, 9, 30), date(2024, 12, 31), date(2025, 3, 31)]
        q = pd.DataFrame({"company_id": 1, "period_end": ends, "result_date": ends, "eps": [1.0, 2, 3, 4, 5],
                          "pat": 1.0, "ebitda": 1.0, "revenue_from_operations": 1.0, "diluted_outstanding_shares": 10.0})
        t = ttm_series(q)
        self.assertEqual(len(t), 2)
        self.assertAlmostEqual(t.iloc[0]["eps_ttm"], 10.0)
        self.assertEqual(t.iloc[0]["available"], date(2025, 2, 14))  # Dec quarter + 45 days

    def test_valuation_history_only_uses_filed_eps(self):
        closes = pd.DataFrame({"company_id": 1, "d": pd.bdate_range("2025-01-01", "2025-04-30").date, "close": 100.0})
        ttm = pd.DataFrame({"company_id": [1], "period_end": [date(2024, 12, 31)], "available": [date(2025, 2, 14)],
                            "shares": [10.0], "eps_ttm": [5.0]})
        vh = valuation_history(closes, ttm, pd.DataFrame(), 1)
        self.assertEqual(str(vh["month"].iloc[0]), "2025-02-28")  # nothing before filing
        self.assertAlmostEqual(vh["pe"].iloc[0], 20.0)


if __name__ == "__main__":
    unittest.main()
