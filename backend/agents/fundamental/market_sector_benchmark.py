"""
Market & Sector Benchmark Engine

Compares individual company metrics against:
1. Broader Sector Medians (e.g. IT, Banking, Auto)
2. Broad Market Benchmark (NIFTY 500 Universe Medians)
"""

from typing import Dict, Any, Optional, Tuple, List
import pandas as pd
import numpy as np

from datetime import date
from backend.database.connection import get_connection
from backend.agents.common.point_in_time import effective_as_of, financials_available_sql
from backend.agents.fundamental.schema import (
    MarketAndSectorComparison,
    DataDiagnosticRequest,
)
from backend.agents.fundamental.formatting import format_percentage_diff


class MarketSectorBenchmarkEngine:
    """
    Evaluates macro sector-level and universe-level comparative positioning.
    """

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self._connection = connection

    @property
    def connection(self):
        if self._connection is None:
            self._connection = get_connection()
        return self._connection

    def benchmark_macro_context(
        self,
        company_id: int,
        sector_id: Optional[int],
        sector_name: str,
        target_roe: Optional[float],
        target_pat_margin: Optional[float],
        target_rev_growth: Optional[float],
        target_pe: Optional[float],
        as_of_date: Optional[date] = None,
    ) -> Tuple[MarketAndSectorComparison, List[DataDiagnosticRequest]]:
        """
        Pull aggregate sector and universe medians to establish macro context.
        """
        diagnostics: List[DataDiagnosticRequest] = []
        cursor = self.connection.cursor()
        try:
            # Query Sector & Universe Medians from fundamental_features
            query = """
                SELECT 
                    c.sector_id,
                    ff.roe, ff.pat_margin, ff.revenue_yoy_growth, ff.pe_ratio
                FROM fundamental_features ff
                JOIN companies c ON ff.company_id = c.company_id
                WHERE ff.period_type = 'annual'
                  AND (ff.company_id, ff.period_end_date) IN (
                      SELECT company_id, MAX(period_end_date)
                      FROM fundamental_features
                      WHERE period_type = 'annual' AND {avail}
                      GROUP BY company_id
                  );
            """.format(avail=financials_available_sql("period_end_date"))
            cursor.execute(query, (effective_as_of(as_of_date),))
            rows = cursor.fetchall()
            cols = [desc[0] for desc in cursor.description]

            if not rows:
                return self._empty_benchmark(sector_name), diagnostics

            df_all = pd.DataFrame(rows, columns=cols)
            return self.calculate_from_df(
                df_all=df_all,
                sector_id=sector_id,
                sector_name=sector_name,
                target_roe=target_roe,
                target_pat_margin=target_pat_margin,
                target_rev_growth=target_rev_growth,
                target_pe=target_pe,
            )
        finally:
            cursor.close()

    @classmethod
    def calculate_from_df(
        cls,
        df_all: pd.DataFrame,
        sector_id: Optional[int],
        sector_name: str,
        target_roe: Optional[float],
        target_pat_margin: Optional[float],
        target_rev_growth: Optional[float],
        target_pe: Optional[float],
        as_of_date: Optional[date] = None,
    ) -> Tuple[MarketAndSectorComparison, List[DataDiagnosticRequest]]:
        """
        Compute comparative metrics from a universe DataFrame with rigorous percentage point labels.
        """
        diagnostics: List[DataDiagnosticRequest] = []

        # Market universe (all stocks in df_all)
        m_roe = float(df_all["roe"].dropna().median()) if "roe" in df_all and not df_all["roe"].dropna().empty else None
        m_margin = float(df_all["pat_margin"].dropna().median()) if "pat_margin" in df_all and not df_all["pat_margin"].dropna().empty else None
        m_growth = float(df_all["revenue_yoy_growth"].dropna().median()) if "revenue_yoy_growth" in df_all and not df_all["revenue_yoy_growth"].dropna().empty else None
        m_pe = float(df_all["pe_ratio"].dropna().median()) if "pe_ratio" in df_all and not df_all["pe_ratio"].dropna().empty else None

        # Sector subset
        if sector_id and "sector_id" in df_all:
            df_sec = df_all[df_all["sector_id"] == sector_id]
        else:
            df_sec = df_all

        sec_count = len(df_sec)
        s_roe = float(df_sec["roe"].dropna().median()) if not df_sec["roe"].dropna().empty else None
        s_margin = float(df_sec["pat_margin"].dropna().median()) if not df_sec["pat_margin"].dropna().empty else None
        s_growth = float(df_sec["revenue_yoy_growth"].dropna().median()) if not df_sec["revenue_yoy_growth"].dropna().empty else None
        s_pe = float(df_sec["pe_ratio"].dropna().median()) if not df_sec["pe_ratio"].dropna().empty else None

        # Sector Relative Commentary with explicit metric and percentage point math
        if target_roe is not None and s_roe is not None:
            sec_perf = format_percentage_diff(
                target_val=target_roe,
                benchmark_val=s_roe,
                metric_name="ROE",
                target_label="Company",
                benchmark_label=f"{sector_name} sector median",
            )
        else:
            sec_perf = f"Sector comparative metrics tracked across {sec_count} sector constituents."

        # Market Relative Commentary
        if target_roe is not None and m_roe is not None:
            mkt_perf = format_percentage_diff(
                target_val=target_roe,
                benchmark_val=m_roe,
                metric_name="ROE",
                target_label="Company",
                benchmark_label="NIFTY 500 market median",
            )
        else:
            mkt_perf = "Broad market context calculated across active universe."

        comp = MarketAndSectorComparison(
            sector_name=sector_name or "Sector Average",
            sector_peers_count=sec_count,
            sector_median_roe=round(s_roe, 4) if s_roe is not None else None,
            sector_median_pat_margin=round(s_margin, 4) if s_margin is not None else None,
            sector_median_revenue_growth=round(s_growth, 4) if s_growth is not None else None,
            sector_median_pe=round(s_pe, 2) if s_pe is not None else None,
            sector_relative_performance=sec_perf,
            market_benchmark_name="NIFTY 500 Universe",
            market_median_roe=round(m_roe, 4) if m_roe is not None else None,
            market_median_pat_margin=round(m_margin, 4) if m_margin is not None else None,
            market_median_revenue_growth=round(m_growth, 4) if m_growth is not None else None,
            market_median_pe=round(m_pe, 2) if m_pe is not None else None,
            market_relative_performance=mkt_perf,
        )

        return comp, diagnostics

    @classmethod
    def _empty_benchmark(cls, sector_name: str) -> MarketAndSectorComparison:
        return MarketAndSectorComparison(
            sector_name=sector_name or "General Sector",
            sector_relative_performance="Sector data unavailable.",
            market_relative_performance="Market benchmark data unavailable.",
        )

    def close(self):
        if not self._external_conn and self._connection:
            self._connection.close()
