"""
Fundamental Analysis Agent - Master Orchestrator

Coordinates data extraction from financial statements, fundamental feature stores,
DuPont return decomposition, Piotroski forensic auditing, dynamic peer benchmarking,
Cash Conversion Bridge (PAT -> CFO -> FCF), Cost Structure & Operating Leverage,
Cross-Statement Triangulation, Macro Sector & Market Benchmarking, and 5-Pillar Scorecard.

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
from backend.agents.fundamental.statement_analyzer import StatementAnalyzer
from backend.agents.fundamental.forensics import ForensicAccountingAnalyzer
from backend.agents.fundamental.peer_benchmark import PeerBenchmarkEngine
from backend.agents.fundamental.scorecard import FundamentalScorecardEngine
from backend.agents.fundamental.cash_flow_bridge import CashFlowBridgeEngine
import logging
from backend.agents.fundamental.cost_structure import CostStructureAnalyzer
from backend.agents.fundamental.cross_statement import CrossStatementTriangulator
from backend.agents.fundamental.market_sector_benchmark import MarketSectorBenchmarkEngine
from backend.agents.fundamental.data_quality import DataQualityAuditor
from backend.agents.common.evidence_store import AgentEvidenceStore
from backend.agents.common.point_in_time import effective_as_of, financials_available_sql
from backend.agents.common.symbol_resolver import resolve_company
from backend.agents.fundamental.research_data import (
    load_daily_closes, load_quarterly_income, peer_valuations, ttm_series, valuation_history,
)
from backend.agents.fundamental.research_report import ResearchReportBuilder

logger = logging.getLogger(__name__)


class FundamentalAnalysisAgent:
    """
    Fundamental Analysis Agent for DynamiVest.
    Produces comprehensive, forensic equity research reports grounded in clean financial data.
    """

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self._connection = connection
        self.peer_engine = PeerBenchmarkEngine(connection=connection)
        self.macro_engine = MarketSectorBenchmarkEngine(connection=connection)
        self.evidence_store = AgentEvidenceStore(connection=connection)

    @property
    def connection(self):
        if self._connection is None:
            self._connection = get_connection()
        return self._connection

    def analyze(self, symbol: str, as_of_date: Optional[date] = None) -> Optional[FundamentalAnalysisReport]:
        """
        Execute full fundamental, forensic, and cross-statement analysis for a given company ticker.

        Only statements that were publicly filed on or before `as_of_date` (today when
        omitted) are used, and the price is the last close on or before that date.
        """
        pit_date = effective_as_of(as_of_date)
        resolved = resolve_company(self.connection, symbol)
        if resolved is None:
            return None
        company_id = resolved.company_id
        resolved_sym = resolved.symbol
        company_name = resolved.company_name
        ind_id = resolved.industry_id
        sec_id = resolved.sector_id
        sec_name = resolved.sector_name or "General Sector"
        ind_name = resolved.industry_name or "General Industry"
        is_financial = "Bank" in sec_name or "Financial" in sec_name or "Bank" in ind_name
        avail = financials_available_sql("period_end")
        avail_feat = financials_available_sql("period_end_date")

        cursor = self.connection.cursor()
        try:
            # 2. Fetch Multi-Year Income Statements
            cursor.execute(
                """
                SELECT *
                FROM income_statement_preferred
                WHERE company_id = %s AND period_type = 'annual' AND {avail}
                ORDER BY period_end ASC;
                """.format(avail=avail),
                (company_id, pit_date),
            )
            inc_cols = [desc[0] for desc in cursor.description]
            inc_rows = cursor.fetchall()
            df_inc_a = pd.DataFrame(inc_rows, columns=inc_cols)

            # 3. Fetch Multi-Year Balance Sheets
            cursor.execute(
                """
                SELECT *
                FROM balance_sheet_preferred
                WHERE company_id = %s AND period_type = 'annual' AND {avail}
                ORDER BY period_end ASC;
                """.format(avail=avail),
                (company_id, pit_date),
            )
            bal_cols = [desc[0] for desc in cursor.description]
            bal_rows = cursor.fetchall()
            df_bal_a = pd.DataFrame(bal_rows, columns=bal_cols)

            # 4. Fetch Multi-Year Cash Flow Statements
            cursor.execute(
                """
                SELECT *
                FROM cash_flow_statement_preferred
                WHERE company_id = %s AND period_type = 'annual' AND {avail}
                ORDER BY period_end ASC;
                """.format(avail=avail),
                (company_id, pit_date),
            )
            cf_cols = [desc[0] for desc in cursor.description]
            cf_rows = cursor.fetchall()
            df_cf_a = pd.DataFrame(cf_rows, columns=cf_cols)

            # 5. Fetch Multi-Year Precomputed Fundamental Features
            cursor.execute(
                """
                SELECT *
                FROM fundamental_features
                WHERE company_id = %s AND period_type = 'annual' AND {avail}
                ORDER BY period_end_date ASC;
                """.format(avail=avail_feat),
                (company_id, pit_date),
            )
            feat_cols = [desc[0] for desc in cursor.description]
            feat_rows = cursor.fetchall()
            df_feat_a = pd.DataFrame(feat_rows, columns=feat_cols)

            # 6. Fetch Latest Close Price
            cursor.execute(
                """
                SELECT close_price
                FROM price_history_clean
                WHERE company_id = %s AND timeframe = '1d'
                  AND (candle_datetime AT TIME ZONE 'Asia/Kolkata')::date <= %s
                ORDER BY candle_datetime DESC
                LIMIT 1;
                """,
                (company_id, pit_date),
            )
            price_row = cursor.fetchone()
            last_price = float(price_row[0]) if price_row else 0.0

        finally:
            cursor.close()

        if df_inc_a.empty and df_feat_a.empty:
            return None

        all_diagnostics: List[DataDiagnosticRequest] = []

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
            as_of_date=pit_date,
        )

        # D. Cash Conversion Bridge (PAT -> CFO -> FCF)
        cash_bridge, d_cf = CashFlowBridgeEngine.analyze(
            df_inc_annual=df_inc_a,
            df_bal_annual=df_bal_a,
            df_cf_annual=df_cf_a,
            is_financial=is_financial,
        )
        all_diagnostics.extend(d_cf)

        # E. Cost Structure & Operating Leverage
        cost_structure, d_cs = CostStructureAnalyzer.analyze(
            df_inc_annual=df_inc_a,
            is_financial=is_financial,
        )
        all_diagnostics.extend(d_cs)

        # F. Cross-Statement Consistency Triangulation
        cross_statement, d_cst = CrossStatementTriangulator.analyze(
            df_inc_annual=df_inc_a,
            df_bal_annual=df_bal_a,
            df_cf_annual=df_cf_a,
            is_financial=is_financial,
        )
        all_diagnostics.extend(d_cst)

        # G. Macro Sector & Broad Market Benchmarking
        latest_feat = df_feat_a.iloc[-1] if not df_feat_a.empty else pd.Series()
        t_roe = self._float(latest_feat.get("roe"))
        t_pat_m = self._float(latest_feat.get("pat_margin"))
        t_rev_g = self._float(latest_feat.get("revenue_yoy_growth"))
        t_pe = self._float(latest_feat.get("pe_ratio"))

        market_sector, d_ms = self.macro_engine.benchmark_macro_context(
            company_id=company_id,
            sector_id=sec_id,
            sector_name=sec_name,
            target_roe=t_roe,
            target_pat_margin=t_pat_m,
            target_rev_growth=t_rev_g,
            target_pe=t_pe,
            as_of_date=pit_date,
        )
        all_diagnostics.extend(d_ms)

        # H. Data Quality & Metric Reconciliation Audit
        data_quality, d_dq = DataQualityAuditor.audit(
            df_inc_annual=df_inc_a,
            df_bal_annual=df_bal_a,
            df_cf_annual=df_cf_a,
            df_feat_annual=df_feat_a,
            dupont=dupont,
            is_financial=is_financial,
        )
        all_diagnostics.extend(d_dq)

        # I. 5-Pillar Scorecard & Health Grade
        scorecard = FundamentalScorecardEngine.compute_scorecard(
            df_feat_annual=df_feat_a,
            piotroski_score=forensics.piotroski.total_score,
            sloan_ratio=forensics.sloan_accrual_ratio,
            is_financial=is_financial,
        )

        # J. Executive Research Synthesis
        synthesis = self._synthesize_fundamental_verdict(
            company_name=company_name,
            scorecard=scorecard,
            forensics=forensics,
            dupont=dupont,
            peer_benchmark=peer_benchmark,
            cash_bridge=cash_bridge,
            cost_structure=cost_structure,
            cross_statement=cross_statement,
            market_sector=market_sector,
            data_quality=data_quality,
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

        research = None
        try:
            research = self._build_research_report(
                company_id=company_id, symbol=resolved_sym, company_name=company_name,
                industry_id=ind_id, sector_id=sec_id, is_financial=is_financial, pit_date=pit_date,
                df_inc_a=df_inc_a, df_bal_a=df_bal_a, df_cf_a=df_cf_a, forensics=forensics,
            )
        except Exception as ex:
            logger.warning("Research report failed for %s: %s", resolved_sym, ex, exc_info=True)
            self.connection.rollback()

        report = FundamentalAnalysisReport(
            metadata=meta,
            dupont_analysis=dupont,
            forensics=forensics,
            peer_benchmark=peer_benchmark,
            cash_conversion_bridge=cash_bridge,
            cost_structure=cost_structure,
            cross_statement=cross_statement,
            market_sector_benchmark=market_sector,
            scorecard=scorecard,
            synthesis=synthesis,
            data_quality=data_quality,
            diagnostic_requests=all_diagnostics,
            analysis_timestamp=datetime.now(),
            research_report=research.to_dict() if research else None,
            as_of_date=str(pit_date),
        )

        # Persist machine-readable snapshot to AgentEvidenceStore
        try:
            latest_as_of = (
                pd.to_datetime(df_feat_a["as_of_date"].iloc[-1]).date()
                if not df_feat_a.empty and "as_of_date" in df_feat_a.columns
                else date.today()
            )
            self.evidence_store.save_analysis(
                entity_id=meta.symbol,
                agent_type="FUNDAMENTAL",
                structured_output=report.to_dict(),
                data_as_of=latest_as_of,
                company_id=meta.company_id,
                entity_type="COMPANY",
                agent_version="1.0",
                confidence_score=round(scorecard.overall_fundamental_score / 100.0, 4),
                input_lineage={
                    "income_statements_count": len(df_inc_a),
                    "features_count": len(df_feat_a),
                    "health_grade": scorecard.health_grade,
                    "latest_fiscal_year": latest_fy,
                },
                pit_as_of=as_of_date,
            )
        except Exception as ex:
            logger.warning("Failed to persist fundamental analysis to evidence store: %s", ex)

        return report

    def _build_research_report(
        self, company_id, symbol, company_name, industry_id, sector_id, is_financial, pit_date,
        df_inc_a, df_bal_a, df_cf_a, forensics,
    ):
        """Point-in-time research report: quality, growth, margins, balance sheet,
        cash flow, valuation vs history and peers, red flags, thesis and risks."""
        from datetime import timedelta

        conn = self.connection
        inc_q = load_quarterly_income(conn, [company_id], pit_date)
        ttm = ttm_series(inc_q)
        if not ttm.empty:
            ttm["available"] = pd.to_datetime(ttm["available"])
            ttm = ttm[ttm["available"] <= pd.Timestamp(pit_date)]
        ttm_latest = ttm.sort_values("period_end").iloc[-1].to_dict() if not ttm.empty else {}

        closes = load_daily_closes(conn, [company_id], pit_date, start=pit_date - timedelta(days=365 * 6))
        price = float(closes["close"].iloc[-1]) if not closes.empty else None
        price_date = closes["d"].iloc[-1] if not closes.empty else None
        eq = pd.DataFrame()
        if not df_bal_a.empty:
            eq = df_bal_a[["period_end", "result_date"]].copy()
            reserves = pd.to_numeric(df_bal_a.get("reserves"), errors="coerce")
            capital = pd.to_numeric(df_bal_a.get("equity_capital"), errors="coerce").fillna(0)
            eq["total_equity"] = pd.to_numeric(df_bal_a["total_equity"], errors="coerce").fillna(capital + reserves)
        vh = valuation_history(closes, ttm, eq, company_id)

        cur = conn.cursor()
        try:
            if industry_id:
                cur.execute("SELECT company_id FROM companies WHERE industry_id = %s", (industry_id,))
            else:
                cur.execute("SELECT company_id FROM companies WHERE sector_id = %s", (sector_id,))
            peer_ids = [r[0] for r in cur.fetchall()]
            if len(peer_ids) < 4 and sector_id:
                cur.execute("SELECT company_id FROM companies WHERE sector_id = %s", (sector_id,))
                peer_ids = list({*peer_ids, *[r[0] for r in cur.fetchall()]})
        finally:
            cur.close()
        peers = peer_valuations(conn, peer_ids[:40], pit_date) if peer_ids else pd.DataFrame()

        return ResearchReportBuilder(
            symbol=symbol, company_name=company_name, as_of=pit_date, is_financial=is_financial,
            inc_a=df_inc_a, bal_a=df_bal_a, cf_a=df_cf_a, inc_q=inc_q,
            price=price, price_date=price_date, ttm=ttm_latest, valuation_hist=vh, peers=peers,
            forensics=forensics.to_dict() if forensics is not None else None,
        ).build()

    def _synthesize_fundamental_verdict(
        self,
        company_name: str,
        scorecard: FundamentalPillarsScorecard,
        forensics: ForensicAccountingChecks,
        dupont: DuPontAnalysis,
        peer_benchmark: PeerBenchmarkAnalysis,
        cash_bridge: CashConversionBridge,
        cost_structure: CostStructureAndMargins,
        cross_statement: CrossStatementTriangulation,
        market_sector: MarketAndSectorComparison,
        data_quality: DataQualityAudit,
        df_feat_a: pd.DataFrame,
        is_financial: bool,
    ) -> ExecutiveFundamentalSynthesis:
        """
        Synthesize evidence into actionable executive thesis for downstream Reasoning Agent.
        """
        strengths: List[str] = []
        weaknesses: List[str] = []
        risks: List[str] = []

        # Synthesize Strengths
        if scorecard.profitability_score >= 80:
            strengths.append(f"High capital profitability (Score {scorecard.profitability_score}/100) anchored by {dupont.primary_roe_driver}.")
        if scorecard.solvency_score >= 85:
            strengths.append(f"Sound balance sheet structure with minimal gearing risk (Solvency Score {scorecard.solvency_score}/100).")
        if cash_bridge.conversion_quality_tier and "High Cash" in cash_bridge.conversion_quality_tier:
            strengths.append("Reliable cash conversion: Operating cash flow reliably funds capital expenditures.")
        if forensics.piotroski.total_score >= 8:
            strengths.append(f"Strong Piotroski F-Score ({forensics.piotroski.total_score}/9) reflecting broad financial criteria satisfaction.")
        for p_sig in forensics.positive_quality_signals:
            if len(strengths) < 5:
                strengths.append(p_sig)

        # Synthesize Weaknesses
        if scorecard.growth_score < 50:
            weaknesses.append("Top-line revenue or operating profit growth has decelerated.")
        if cost_structure.margin_headwinds:
            weaknesses.extend(cost_structure.margin_headwinds[:2])
        if cross_statement.revenue_receivables_cfo_state != "Consistent":
            weaknesses.append(f"Cross-statement observation: {cross_statement.revenue_receivables_cfo_state}.")
        if scorecard.valuation_attractiveness_score < 40:
            weaknesses.append("Valuation multiples trade at a premium relative to historical averages.")

        # Synthesize Critical Risks
        if forensics.red_flags:
            risks.extend(forensics.red_flags)
        if cross_statement.triangulation_flags:
            for tf in cross_statement.triangulation_flags:
                if "Warning" in tf or "surged" in tf or "lagging" in tf:
                    risks.append(tf)

        if not risks:
            risks.append("Market competition, industry cyclicality, and macroeconomic demand sensitivity.")

        # Overall Fundamental Bias (Evidence-based terminology)
        if scorecard.health_grade in ["A+", "A"]:
            bias = "High Fundamental Quality"
            headline = f"{company_name} demonstrates strong return on capital, robust balance sheet strength, and solid cash conversion."
        elif scorecard.health_grade in ["B+", "B"]:
            bias = "Sound Business with Specific Monitoring Areas"
            headline = f"{company_name} exhibits resilient operating metrics with stable core earnings, though requires monitoring on margin and working capital trends."
        elif scorecard.health_grade == "C":
            bias = "Vulnerable Fundamentals"
            headline = f"{company_name} displays subdued return on capital and elevated debt or working capital friction."
        else:
            bias = "Distressed / High Risk Profile"
            headline = f"{company_name} shows significant fundamental deterioration and elevated solvency or earnings-quality risks."

        sustainability = (
            f"Earnings quality is classified as {forensics.accrual_quality}. "
            f"{cash_bridge.conversion_drivers_narrative} "
            f"{cost_structure.margin_sustainability_summary}"
        )

        catalysts = [
            "Quarterly revenue and operating profit margin trajectory",
            "Working capital efficiency and Free Cash Flow generation",
            "Comparative positioning vs industry peer group medians",
        ]

        return ExecutiveFundamentalSynthesis(
            headline_verdict=headline,
            overall_fundamental_bias=bias,
            key_strengths=strengths,
            key_weaknesses=weaknesses,
            critical_risks=risks,
            earnings_sustainability_assessment=sustainability,
            catalysts_to_watch=catalysts,
        )

    @staticmethod
    def _float(val: Any) -> Optional[float]:
        if val is None or pd.isna(val):
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None

    def close(self):
        self.peer_engine.close()
        self.macro_engine.close()
        if not self._external_conn and self._connection:
            self._connection.close()
