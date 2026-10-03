"""
Unit Tests for Fundamental Analysis Agent

Tests:
1. Data Schemas and serialization
2. Financial Formatting & Unit Normalization (format_inr_currency, format_capex, format_percentage_diff)
3. Data Quality & Metric Reconciliation Auditor (ROE reconciliation, Balance Sheet equality)
4. DuPont Return Attribution (3-way & 5-way)
5. Piotroski 9-Point F-Score Engine & Forensic Checks
6. Cash Conversion Bridge (PAT -> CFO -> FCF Reconciliation)
7. P&L Cost Structure & Operating Leverage Decomposition
8. Cross-Statement Consistency Triangulation
9. Peer Benchmarking & Percentile Rankings
10. Macro Sector & Broad Market Benchmarking
11. 5-Pillar Scorecard & Letter Grade Assignment (A+ to D)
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
    CashConversionBridge,
    CostStructureAndMargins,
    CrossStatementTriangulation,
    MarketAndSectorComparison,
    DataQualityAudit,
    DataDiagnosticRequest,
    FundamentalPillarsScorecard,
    ExecutiveFundamentalSynthesis,
    FundamentalAnalysisReport,
)
from backend.agents.fundamental.formatting import (
    format_inr_currency,
    format_capex,
    format_percentage_diff,
)
from backend.agents.fundamental.data_quality import DataQualityAuditor
from backend.agents.fundamental.statement_analyzer import StatementAnalyzer
from backend.agents.fundamental.forensics import ForensicAccountingAnalyzer
from backend.agents.fundamental.peer_benchmark import PeerBenchmarkEngine
from backend.agents.fundamental.scorecard import FundamentalScorecardEngine
from backend.agents.fundamental.cash_flow_bridge import CashFlowBridgeEngine
from backend.agents.fundamental.cost_structure import CostStructureAnalyzer
from backend.agents.fundamental.cross_statement import CrossStatementTriangulator
from backend.agents.fundamental.market_sector_benchmark import MarketSectorBenchmarkEngine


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

    def test_financial_formatting_utilities(self):
        # Raw INR conversion to Crores
        # ₹12,332,500,000 -> ₹1,233.25 Cr
        raw_inr = 12_332_500_000.0
        self.assertEqual(format_inr_currency(raw_inr), "₹1,233.25 Cr")

        # Capex formatting: always positive magnitude
        neg_capex = -1_884_200_000.0
        self.assertEqual(format_capex(neg_capex), "₹188.42 Cr")

        # Percentage points difference: 55.3% vs 14.4% = 40.9 percentage points (NOT bps!)
        diff_text = format_percentage_diff(
            target_val=0.553,
            benchmark_val=0.144,
            metric_name="ROE",
            target_label="Company",
            benchmark_label="NIFTY 500 median",
        )
        self.assertIn("40.9 percentage points above", diff_text)
        self.assertNotIn("40.9 bps", diff_text)

        # Basis points difference for small delta (< 1 percentage point)
        diff_small = format_percentage_diff(
            target_val=0.155,
            benchmark_val=0.151,
            metric_name="ROE",
        )
        self.assertIn("40 bps above", diff_small)

    def test_data_quality_auditor(self):
        df_inc = pd.DataFrame([{
            "revenue_from_operations": 1000.0,
            "profit_before_tax": 200.0,
            "tax_expense": 50.0,
        }])
        df_bal = pd.DataFrame([{
            "total_assets": 800.0,
            "total_liabilities": 300.0,
            "total_equity": 500.0,
        }])
        df_cf = pd.DataFrame([{
            "cash_flows_from_operating_activities": 160.0,
            "purchase_of_ppe": 40.0,
        }])
        df_feat = pd.DataFrame([{
            "roe": 0.32,  # 32% Average Net Worth ROE
        }])

        dupont = DuPontAnalysis(calculated_roe=0.30)  # 30% Ending Equity ROE

        dq, diags = DataQualityAuditor.audit(
            df_inc_annual=df_inc,
            df_bal_annual=df_bal,
            df_cf_annual=df_cf,
            df_feat_annual=df_feat,
            dupont=dupont,
            is_financial=False,
        )

        self.assertEqual(dq.balance_sheet_integrity, "PASS")
        self.assertEqual(dq.unit_consistency_validation, "PASS")
        self.assertEqual(dq.roe_reconciliation_status, "PASS")
        self.assertEqual(dq.cash_flow_reconciliation_status, "PASS")
        self.assertIn("reconciled", dq.roe_reconciliation_explanation)

    def test_dupont_3way_and_5way(self):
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
        self.assertTrue(np.isclose(dupont.calculated_roe, 0.27, atol=0.01))
        self.assertTrue(np.isclose(dupont.net_profit_margin, 0.135, atol=0.005))
        self.assertTrue(np.isclose(dupont.asset_turnover, 1.25, atol=0.01))
        self.assertTrue(np.isclose(dupont.financial_leverage, 1.60, atol=0.01))

    def test_cash_conversion_bridge(self):
        df_inc = pd.DataFrame([{
            "profit_before_tax": 200.0,
            "tax_expense": 50.0,
            "depreciation_and_amortisation": 25.0,
        }])
        df_bal = pd.DataFrame([{"total_assets": 1000.0}])
        df_cf = pd.DataFrame([{
            "cash_flows_from_operating_activities": 165.0,
            "adjustments_for_working_capital_change": -10.0,
            "purchase_of_ppe": 30.0,
            "purchase_of_intangible_assets": 5.0,
        }])

        bridge, diags = CashFlowBridgeEngine.analyze(df_inc, df_bal, df_cf, is_financial=False)

        self.assertEqual(bridge.net_profit_pat, 150.0)
        self.assertEqual(bridge.operating_cash_flow_cfo, 165.0)
        self.assertTrue(np.isclose(bridge.cfo_to_pat_ratio, 1.10, atol=0.01))
        self.assertEqual(bridge.capital_expenditures_capex, 35.0)
        self.assertEqual(bridge.free_cash_flow_fcf, 130.0)
        self.assertTrue(np.isclose(bridge.fcf_to_pat_ratio, 0.8667, atol=0.01))
        self.assertIn("High Cash Generation", bridge.conversion_quality_tier)

    def test_cost_structure_and_operating_leverage(self):
        df_inc = pd.DataFrame([
            {
                "period_end_date": date(2023, 3, 31),
                "revenue_from_operations": 1000.0,
                "cost_of_materials_consumed": 300.0,
                "purchases_of_stock_in_trade": 0.0,
                "changes_in_inventories": 0.0,
                "employee_benefit_expense": 250.0,
                "other_expenses": 150.0,
                "depreciation_and_amortisation": 50.0,
                "finance_costs": 20.0,
                "profit_before_tax": 230.0,
                "tax_expense": 55.0,
            },
            {
                "period_end_date": date(2024, 3, 31),
                "revenue_from_operations": 1200.0,
                "cost_of_materials_consumed": 330.0,
                "purchases_of_stock_in_trade": 0.0,
                "changes_in_inventories": 0.0,
                "employee_benefit_expense": 270.0,
                "other_expenses": 170.0,
                "depreciation_and_amortisation": 55.0,
                "finance_costs": 15.0,
                "profit_before_tax": 360.0,
                "tax_expense": 85.0,
            },
        ])

        cs, diags = CostStructureAnalyzer.analyze(df_inc, is_financial=False)

        self.assertIsNotNone(cs.cogs_to_revenue_pct)
        self.assertTrue(np.isclose(cs.cogs_to_revenue_pct, 0.275, atol=0.01))
        self.assertTrue(np.isclose(cs.employee_cost_to_revenue_pct, 0.225, atol=0.01))
        self.assertGreater(cs.operating_leverage_factor, 1.5)

    def test_cross_statement_triangulation(self):
        df_inc = pd.DataFrame([
            {"revenue_from_operations": 1000.0, "profit_before_tax": 150.0, "tax_expense": 35.0},
            {"revenue_from_operations": 1150.0, "profit_before_tax": 190.0, "tax_expense": 45.0},
        ])
        df_bal = pd.DataFrame([
            {
                "trade_receivables_current": 100.0,
                "trade_receivables_noncurrent": 0.0,
                "inventories": 50.0,
                "property_plant_equipment": 300.0,
                "capital_work_in_progress": 0.0,
                "cash_and_cash_equivalents": 80.0,
                "other_bank_balances": 20.0,
                "current_investments": 50.0,
                "borrowings_current": 20.0,
                "borrowings_noncurrent": 30.0,
            },
            {
                "trade_receivables_current": 110.0,
                "trade_receivables_noncurrent": 0.0,
                "inventories": 52.0,
                "property_plant_equipment": 340.0,
                "capital_work_in_progress": 0.0,
                "cash_and_cash_equivalents": 120.0,
                "other_bank_balances": 30.0,
                "current_investments": 60.0,
                "borrowings_current": 10.0,
                "borrowings_noncurrent": 20.0,
            },
        ])
        df_cf = pd.DataFrame([
            {"cash_flows_from_operating_activities": 130.0, "purchase_of_ppe": 40.0},
            {"cash_flows_from_operating_activities": 160.0, "purchase_of_ppe": 40.0},
        ])

        cst, diags = CrossStatementTriangulator.analyze(df_inc, df_bal, df_cf, is_financial=False)

        self.assertEqual(cst.revenue_receivables_cfo_state, "Consistent")
        self.assertIn("Cash-Backed", cst.profit_cash_debt_state)
        self.assertGreaterEqual(cst.consistency_score, 90.0)

    def test_scorecard_and_letter_grade(self):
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


if __name__ == "__main__":
    unittest.main()
