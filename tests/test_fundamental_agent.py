"""
Unit Tests for Fundamental Analysis Agent

Tests:
1. Data Schemas and serialization
2. DuPont Return Attribution (3-way & 5-way)
3. Piotroski 9-Point F-Score Engine
4. Forensic Accounting & Earnings Quality Checks (Sloan Accrual, Divergence)
5. Peer Cross-Sectional Benchmarking (Percentile rank, median, dispersion)
6. 5-Pillar Scorecard & Letter Grade Assignment (A+ to D)
7. Financials vs Corporates Dual-Framework distinction
"""

import unittest
import pandas as pd
import numpy as np
from datetime import date, datetime

from backend.agents.fundamental.schema import (
    CompanyMetadata,
    DuPontAnalysis,
    PiotroskiFScore,
    ForensicAccountingChecks,
    PeerMetricComparison,
    PeerBenchmarkAnalysis,
    FundamentalPillarsScorecard,
    ExecutiveFundamentalSynthesis,
    FundamentalAnalysisReport,
)
from backend.agents.fundamental.statement_analyzer import StatementAnalyzer
from backend.agents.fundamental.forensics import ForensicAccountingAnalyzer
from backend.agents.fundamental.peer_benchmark import PeerBenchmarkEngine
from backend.agents.fundamental.scorecard import FundamentalScorecardEngine


class TestFundamentalAgent(unittest.TestCase):

    def test_schema_serialization(self):
        meta = CompanyMetadata(
            symbol="TCS",
            company_name="Tata Consultancy Services Ltd.",
            company_id=1,
            sector_name="Information Technology",
            industry_name="IT Services",
            is_financial_institution=False,
            latest_fiscal_year=2024,
            latest_quarter="Q4FY24",
            last_close_price=3950.0,
        )
        d = meta.to_dict()
        self.assertEqual(d["symbol"], "TCS")
        self.assertFalse(d["is_financial_institution"])
        self.assertEqual(d["latest_fiscal_year"], 2024)

    def test_dupont_3way_and_5way(self):
        # Synthetic annual income & balance sheet DataFrames
        df_inc = pd.DataFrame([{
            "period_end_date": date(2024, 3, 31),
            "revenue_from_operations": 1000.0,
            "operating_profit": 200.0,
            "profit_before_tax": 180.0,
            "finance_costs": 20.0,
            "tax_expense": 45.0,
        }])
        df_bal = pd.DataFrame([{
            "period_end_date": date(2024, 3, 31),
            "total_assets": 800.0,
            "total_equity": 500.0,
        }])

        dupont = StatementAnalyzer.compute_dupont_analysis(df_inc, df_bal)

        self.assertIsNotNone(dupont.calculated_roe)
        # ROE = PAT / Equity = (180 - 45) / 500 = 135 / 500 = 0.27 (27.0%)
        self.assertTrue(np.isclose(dupont.calculated_roe, 0.27, atol=0.01))

        # 3-Way: Net Margin * Asset Turnover * Financial Leverage
        # Net Margin = 135 / 1000 = 0.135
        # Asset Turnover = 1000 / 800 = 1.25
        # Leverage = 800 / 500 = 1.6
        self.assertTrue(np.isclose(dupont.net_profit_margin, 0.135, atol=0.005))
        self.assertTrue(np.isclose(dupont.asset_turnover, 1.25, atol=0.01))
        self.assertTrue(np.isclose(dupont.financial_leverage, 1.60, atol=0.01))

        # 5-Way components
        # Tax Burden = PAT / PBT = 135 / 180 = 0.75
        # Interest Burden = PBT / EBIT = 180 / 200 = 0.90
        # Operating Margin = EBIT / Rev = 200 / 1000 = 0.20
        self.assertTrue(np.isclose(dupont.tax_burden, 0.75, atol=0.01))
        self.assertTrue(np.isclose(dupont.interest_burden, 0.90, atol=0.01))
        self.assertTrue(np.isclose(dupont.operating_margin, 0.20, atol=0.01))

    def test_piotroski_f_score_and_forensic_checks(self):
        # Multi-year synthetic data (Year 1 and Year 2)
        df_inc = pd.DataFrame([
            {
                "period_end_date": date(2023, 3, 31),
                "revenue_from_operations": 1000.0,
                "profit_before_tax": 130.0,
                "tax_expense": 30.0,
                "other_income": 10.0,
                "diluted_outstanding_shares": 100.0,
            },
            {
                "period_end_date": date(2024, 3, 31),
                "revenue_from_operations": 1200.0,
                "profit_before_tax": 200.0,
                "tax_expense": 50.0,
                "other_income": 12.0,
                "diluted_outstanding_shares": 100.0,
            },
        ])

        df_bal = pd.DataFrame([
            {
                "period_end_date": date(2023, 3, 31),
                "total_assets": 900.0,
                "borrowings_current": 50.0,
                "borrowings_noncurrent": 100.0,
                "trade_receivables_current": 100.0,
                "inventories": 80.0,
            },
            {
                "period_end_date": date(2024, 3, 31),
                "total_assets": 1000.0,
                "borrowings_current": 30.0,
                "borrowings_noncurrent": 70.0,
                "trade_receivables_current": 110.0,
                "inventories": 85.0,
            },
        ])

        df_cf = pd.DataFrame([
            {
                "period_end_date": date(2023, 3, 31),
                "cash_flows_from_operating_activities": 120.0,
            },
            {
                "period_end_date": date(2024, 3, 31),
                "cash_flows_from_operating_activities": 190.0,
            },
        ])

        df_feat = pd.DataFrame([
            {
                "period_end_date": date(2023, 3, 31),
                "roa": 0.11,
                "current_ratio": 1.5,
                "gross_margin": 0.45,
                "asset_turnover": 1.11,
            },
            {
                "period_end_date": date(2024, 3, 31),
                "roa": 0.15,
                "current_ratio": 1.8,
                "gross_margin": 0.48,
                "asset_turnover": 1.20,
            },
        ])

        forensics = ForensicAccountingAnalyzer.analyze(
            df_inc_annual=df_inc,
            df_bal_annual=df_bal,
            df_cf_annual=df_cf,
            df_feat_annual=df_feat,
            is_financial=False,
        )

        p = forensics.piotroski
        self.assertGreaterEqual(p.total_score, 8)
        self.assertTrue(p.positive_roa)
        self.assertTrue(p.positive_cfo)
        self.assertTrue(p.cfo_greater_than_pat)
        self.assertTrue(p.lower_leverage)

        # Sloan accrual ratio: (PAT - CFO) / Total Assets = (150 - 190) / 1000 = -0.04 (-4%)
        self.assertIsNotNone(forensics.sloan_accrual_ratio)
        self.assertTrue(np.isclose(forensics.sloan_accrual_ratio, -0.04, atol=0.01))
        self.assertIn("High Quality", forensics.accrual_quality)
        self.assertFalse(forensics.revenue_cfo_divergence_warning)
        self.assertFalse(forensics.excessive_other_income_reliance)

    def test_peer_benchmark_percentile_ranks(self):
        # Peer group metrics (5 peers including target)
        peer_data = pd.DataFrame([
            {"company_id": 1, "symbol": "TARGET", "roe": 0.25, "roce": 0.30, "revenue_yoy_growth": 0.12, "debt_to_equity": 0.10, "pe_ratio": 24.0},
            {"company_id": 2, "symbol": "PEER1", "roe": 0.10, "roce": 0.12, "revenue_yoy_growth": 0.08, "debt_to_equity": 0.80, "pe_ratio": 18.0},
            {"company_id": 3, "symbol": "PEER2", "roe": 0.15, "roce": 0.18, "revenue_yoy_growth": 0.10, "debt_to_equity": 0.50, "pe_ratio": 22.0},
            {"company_id": 4, "symbol": "PEER3", "roe": 0.20, "roce": 0.22, "revenue_yoy_growth": 0.11, "debt_to_equity": 0.30, "pe_ratio": 25.0},
            {"company_id": 5, "symbol": "PEER4", "roe": 0.35, "roce": 0.40, "revenue_yoy_growth": 0.18, "debt_to_equity": 0.00, "pe_ratio": 40.0},
        ])

        bench = PeerBenchmarkEngine.calculate_rankings_from_df(
            df_peers=peer_data,
            target_company_id=1,
            industry_name="IT Services",
        )

        self.assertEqual(bench.peer_count, 5)
        # Find roe comparison
        roe_comp = next((c for c in bench.metric_comparisons if c.metric_key == "roe"), None)
        self.assertIsNotNone(roe_comp)
        self.assertEqual(roe_comp.company_value, 0.25)
        self.assertEqual(roe_comp.peer_median, 0.20)
        # Target 0.25 has 4 items <= 0.25 (0.10, 0.15, 0.20, 0.25) out of 5 -> 80.0%
        self.assertEqual(roe_comp.percentile_rank, 80.0)

    def test_scorecard_and_letter_grade(self):
        # Elite compounder features
        df_elite = pd.DataFrame([{
            "revenue_yoy_growth": 0.22,
            "ebitda_yoy_growth": 0.25,
            "pat_yoy_growth": 0.28,
            "eps_yoy_growth": 0.25,
            "roe": 0.32,
            "roce": 0.38,
            "roic": 0.30,
            "pat_margin": 0.22,
            "debt_to_equity": 0.0,
            "interest_coverage": 50.0,
            "current_ratio": 2.5,
            "quick_ratio": 2.0,
            "cfo_to_pat": 1.15,
            "fcf_margin": 0.18,
            "pe_ratio": 22.0,
            "peg_ratio": 0.9,
            "dividend_yield": 0.025,
        }])

        sc_elite = FundamentalScorecardEngine.compute_scorecard(
            df_feat_annual=df_elite,
            piotroski_score=9,
            sloan_ratio=-0.03,
            is_financial=False,
        )

        self.assertGreaterEqual(sc_elite.overall_fundamental_score, 80.0)
        self.assertEqual(sc_elite.health_grade, "A+")

        # Distressed features
        df_distressed = pd.DataFrame([{
            "revenue_yoy_growth": -0.15,
            "ebitda_yoy_growth": -0.30,
            "pat_yoy_growth": -0.40,
            "eps_yoy_growth": -0.40,
            "roe": -0.05,
            "roce": 0.02,
            "roic": 0.01,
            "pat_margin": -0.04,
            "debt_to_equity": 2.8,
            "interest_coverage": 0.8,
            "current_ratio": 0.7,
            "quick_ratio": 0.4,
            "cfo_to_pat": 0.2,
            "fcf_margin": -0.10,
            "pe_ratio": 80.0,
            "peg_ratio": 3.5,
            "dividend_yield": 0.0,
        }])

        sc_distressed = FundamentalScorecardEngine.compute_scorecard(
            df_feat_annual=df_distressed,
            piotroski_score=2,
            sloan_ratio=0.12,
            is_financial=False,
        )

        self.assertLess(sc_distressed.overall_fundamental_score, 40.0)
        self.assertEqual(sc_distressed.health_grade, "D")


if __name__ == "__main__":
    unittest.main()
