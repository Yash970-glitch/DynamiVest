"""
Fundamental Analysis Agent - Master Orchestrator

Coordinates data extraction from financial statements, fundamental feature stores,
DuPont return decomposition, Piotroski forensic auditing, dynamic peer benchmarking,
and 5-pillar scorecard synthesis.

Strict Guardrail:
Produces quantitative fundamental evidence and quality assessments for the Reasoning Agent.
Does NOT independently make final Buy/Sell/Hold or portfolio allocation decisions.
"""

from datetime import datetime, date
from typing import Optional, Dict, Any, List
import pandas as pd
import numpy as np

from backend.database.connection import get_connection
from backend.agents.fundamental.schema import (
    CompanyMetadata,
    DuPontAnalysis,
    ForensicAccountingChecks,
    PeerBenchmarkAnalysis,
    FundamentalPillarsScorecard,
    ExecutiveFundamentalSynthesis,
    FundamentalAnalysisReport,
)
from backend.agents.fundamental.statement_analyzer import StatementAnalyzer
from backend.agents.fundamental.forensics import ForensicAccountingAnalyzer
from backend.agents.fundamental.peer_benchmark import PeerBenchmarkEngine
from backend.agents.fundamental.scorecard import FundamentalScorecardEngine


class FundamentalAnalysisAgent:
    """
    Fundamental Analysis Agent for DynamiVest.
    Produces comprehensive, forensic equity research reports grounded in clean financial data.
    """

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self._connection = connection
        self.peer_engine = PeerBenchmarkEngine(connection=connection)

    @property
    def connection(self):
        if self._connection is None:
            self._connection = get_connection()
        return self._connection

    def analyze(self, symbol: str) -> Optional[FundamentalAnalysisReport]:
        """
        Execute full fundamental and forensic analysis for a given company ticker.
        """
        clean_sym = symbol.strip().upper()
        norm_query = "".join(c for c in clean_sym.lower() if c.isalnum())

        cursor = self.connection.cursor()
        try:
            # 1. Resolve Company Metadata with Sector & Industry Joins
            cursor.execute(
                """
                SELECT 
                    c.company_id, c.symbol, c.company_name, c.industry_id, c.sector_id,
                    COALESCE(s.sector_name, 'General Sector') as sector_name,
                    COALESCE(i.industry_name, 'General Industry') as industry_name
                FROM companies c
                LEFT JOIN sectors s ON c.sector_id = s.sector_id
                LEFT JOIN industries i ON c.industry_id = i.industry_id
                WHERE UPPER(c.symbol) = %s
                   OR c.symbol ILIKE %s
                   OR c.company_name ILIKE %s
                   OR LOWER(REPLACE(REPLACE(c.company_name, ' ', ''), '-', '')) ILIKE %s
                   OR LOWER(REPLACE(REPLACE(c.symbol, ' ', ''), '-', '')) ILIKE %s
                ORDER BY 
                    CASE 
                        WHEN UPPER(c.symbol) = %s THEN 0
                        WHEN LOWER(REPLACE(c.symbol, ' ', '')) = %s THEN 1
                        WHEN LOWER(REPLACE(c.company_name, ' ', '')) ILIKE %s THEN 2
                        ELSE 3
                    END, 
                    c.company_id ASC
                LIMIT 1;
                """,
                (clean_sym, f"%{clean_sym}%", f"%{clean_sym}%", f"%{norm_query}%", f"%{norm_query}%", clean_sym, norm_query, f"%{norm_query}%"),
            )
            company_row = cursor.fetchone()
            if not company_row:
                return None

            company_id, resolved_sym, company_name, ind_id, sec_id, sec_name, ind_name = company_row
            is_financial = "Bank" in sec_name or "Financial" in sec_name or "Bank" in ind_name

            # 2. Fetch Multi-Year Income Statements
            cursor.execute(
                """
                SELECT *
                FROM income_statement
                WHERE company_id = %s AND period_type = 'annual'
                ORDER BY period_end ASC;
                """,
                (company_id,),
            )
            inc_cols = [desc[0] for desc in cursor.description]
            inc_rows = cursor.fetchall()
            df_inc_a = pd.DataFrame(inc_rows, columns=inc_cols) if inc_rows else pd.DataFrame()

            # 3. Fetch Balance Sheet Statements
            cursor.execute(
                """
                SELECT *
                FROM balance_sheet
                WHERE company_id = %s AND period_type = 'annual'
                ORDER BY period_end ASC;
                """,
                (company_id,),
            )
            bal_cols = [desc[0] for desc in cursor.description]
            bal_rows = cursor.fetchall()
            df_bal_a = pd.DataFrame(bal_rows, columns=bal_cols) if bal_rows else pd.DataFrame()

            # 4. Fetch Cash Flow Statements
            cursor.execute(
                """
                SELECT *
                FROM cash_flow_statement
                WHERE company_id = %s AND period_type = 'annual'
                ORDER BY period_end ASC;
                """,
                (company_id,),
            )
            cf_cols = [desc[0] for desc in cursor.description]
            cf_rows = cursor.fetchall()
            df_cf_a = pd.DataFrame(cf_rows, columns=cf_cols) if cf_rows else pd.DataFrame()

            # 5. Fetch Fundamental Features
            cursor.execute(
                """
                SELECT *
                FROM fundamental_features
                WHERE company_id = %s AND period_type = 'annual'
                ORDER BY period_end_date ASC;
                """,
                (company_id,),
            )
            feat_cols = [desc[0] for desc in cursor.description]
            feat_rows = cursor.fetchall()
            df_feat_a = pd.DataFrame(feat_rows, columns=feat_cols) if feat_rows else pd.DataFrame()

            # 6. Fetch Latest Close Price
            cursor.execute(
                """
                SELECT close_price
                FROM price_history
                WHERE company_id = %s AND timeframe = '1d'
                ORDER BY candle_datetime DESC
                LIMIT 1;
                """,
                (company_id,),
            )
            price_row = cursor.fetchone()
            last_price = float(price_row[0]) if price_row else 0.0

        finally:
            cursor.close()

        if df_inc_a.empty and df_feat_a.empty:
            return None

        # ---------------------------------------------------------------------
        # 3. Execute Analytical Components
        # ---------------------------------------------------------------------
        # A. DuPont Analysis
        dupont = StatementAnalyzer.compute_dupont_analysis(df_inc_a, df_bal_a)

        # B. Forensic Accounting & Piotroski Score
        forensics = ForensicAccountingAnalyzer.analyze(
            df_inc_annual=df_inc_a,
            df_bal_annual=df_bal_a,
            df_cf_annual=df_cf_a,
            df_feat_annual=df_feat_a,
            is_financial=is_financial,
        )

        # C. Industry Peer Benchmarking
        peer_benchmark = self.peer_engine.benchmark_company(
            company_id=company_id,
            industry_id=ind_id,
            industry_name=ind_name,
        )

        # D. 5-Pillar Scorecard & Health Grade
        scorecard = FundamentalScorecardEngine.compute_scorecard(
            df_feat_annual=df_feat_a,
            piotroski_score=forensics.piotroski.total_score,
            sloan_ratio=forensics.sloan_accrual_ratio,
            is_financial=is_financial,
        )

        # E. Executive Research Synthesis
        synthesis = self._synthesize_fundamental_verdict(
            company_name=company_name,
            scorecard=scorecard,
            forensics=forensics,
            dupont=dupont,
            peer_benchmark=peer_benchmark,
            df_feat_a=df_feat_a,
            is_financial=is_financial,
        )

        # Metadata
        latest_fy = int(df_inc_a.iloc[-1].get("fiscal_year")) if (not df_inc_a.empty and "fiscal_year" in df_inc_a.columns and pd.notna(df_inc_a.iloc[-1]["fiscal_year"])) else None
        meta = CompanyMetadata(
            symbol=resolved_sym,
            company_name=company_name,
            company_id=company_id,
            sector_name=sec_name,
            industry_name=ind_name,
            is_financial_institution=is_financial,
            latest_fiscal_year=latest_fy,
            latest_quarter=None,
            last_close_price=round(last_price, 2),
        )

        return FundamentalAnalysisReport(
            metadata=meta,
            dupont_analysis=dupont,
            forensics=forensics,
            peer_benchmark=peer_benchmark,
            scorecard=scorecard,
            synthesis=synthesis,
            analysis_timestamp=datetime.now(),
        )

    def _synthesize_fundamental_verdict(
        self,
        company_name: str,
        scorecard: FundamentalPillarsScorecard,
        forensics: ForensicAccountingChecks,
        dupont: DuPontAnalysis,
        peer_benchmark: PeerBenchmarkAnalysis,
        df_feat_a: pd.DataFrame,
        is_financial: bool,
    ) -> ExecutiveFundamentalSynthesis:
        """
        Synthesize evidence into actionable executive thesis for downstream Reasoning Agent.
        """
        strengths: List[str] = []
        weaknesses: List[str] = []
        risks: List[str] = []
        catalysts: List[str] = []

        # 1. Strengths
        if scorecard.profitability_score >= 75.0:
            strengths.append(f"Exceptional profitability profile (Profitability Score: {scorecard.profitability_score}/100) with robust return on capital.")
        if scorecard.solvency_score >= 80.0:
            strengths.append(f"Pristine balance sheet strength ({'Virtually Debt-Free' if not is_financial else 'Robust Capital Adequacy'}) with high solvency safety.")
        if forensics.piotroski.total_score >= 8:
            strengths.append(f"Outstanding Piotroski F-Score ({forensics.piotroski.total_score}/9), confirming broad-based fundamental momentum.")
        for sig in forensics.positive_quality_signals:
            strengths.append(sig)

        # 2. Weaknesses
        if scorecard.growth_score < 45.0:
            weaknesses.append(f"Sluggish revenue or profit growth trajectory (Growth Score: {scorecard.growth_score}/100).")
        if scorecard.cash_flow_quality_score < 45.0:
            weaknesses.append("Cash flow generation lags reported accounting net income, indicating potential working capital friction.")
        if scorecard.valuation_attractiveness_score < 35.0:
            weaknesses.append("Valuation multiples trade at an elevated premium relative to historical growth rates.")

        # 3. Critical Risks & Red Flags
        for rf in forensics.red_flags:
            risks.append(rf)
        if not risks:
            risks.append("No acute forensic red flags, aggressive accruals, or solvency stress detected.")

        # 4. Earnings Sustainability & Verdict
        if scorecard.overall_fundamental_score >= 80.0:
            bias = "High Quality Compounder"
            verdict = f"{company_name} demonstrates Grade {scorecard.health_grade} fundamental quality with elite capital efficiency and pristine balance sheet health."
            sustainability = "Earnings are heavily backed by cash flows, durable operating margins, and strong competitive moats."
        elif scorecard.overall_fundamental_score >= 65.0:
            bias = "Sound Business"
            verdict = f"{company_name} maintains Grade {scorecard.health_grade} solid fundamentals with reliable core profitability and manageable leverage."
            sustainability = "Core operating earnings are sustainable, with stable return metrics relative to industry peers."
        elif scorecard.overall_fundamental_score >= 48.0:
            bias = "Average / Fair Quality"
            verdict = f"{company_name} exhibits Grade {scorecard.health_grade} moderate financial health with mixed profitability and growth dynamics."
            sustainability = "Earnings are moderately sensitive to business-cycle fluctuations and working-capital cycles."
        else:
            bias = "Stressed / High Risk"
            verdict = f"{company_name} reflects Grade {scorecard.health_grade} vulnerable fundamentals requiring close monitoring of debt obligations and cash conversion."
            sustainability = "Reported earnings face headwind from elevated finance costs, margin compression, or weak cash generation."

        # Catalysts
        if dupont.primary_roe_driver:
            catalysts.append(f"ROE Driver: {dupont.primary_roe_driver}.")
        catalysts.append(f"Industry Benchmark: {peer_benchmark.competitive_advantage_summary}")

        return ExecutiveFundamentalSynthesis(
            headline_verdict=verdict,
            overall_fundamental_bias=bias,
            key_strengths=strengths[:4],
            key_weaknesses=weaknesses[:3] if weaknesses else ["No critical operational bottlenecks identified."],
            critical_risks=risks[:4],
            earnings_sustainability_assessment=sustainability,
            catalysts_to_watch=catalysts[:3],
        )

    def close(self):
        if not self._external_conn and self._connection:
            self._connection.close()
        self.peer_engine.close()
