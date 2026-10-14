"""
Industry Peer Benchmarking & Percentile Ranking Engine

Performs dynamic cross-sectional industry comparison across the Nifty 500 universe in PostgreSQL:
- Evaluates peer group medians, means, and ranges for the company's specific industry
- Computes exact percentile ranks (0th to 100th percentile) across profitability, growth, solvency, and valuation
- Dissects relative competitive moat vs peer averages
"""

from typing import Dict, Any, Optional, Tuple, List
import pandas as pd
import numpy as np

from datetime import date
from backend.database.connection import get_connection
from backend.agents.common.point_in_time import effective_as_of, financials_available_sql
from backend.agents.fundamental.schema import (
    PeerMetricComparison,
    PeerBenchmarkAnalysis,
)


class PeerBenchmarkEngine:
    """
    Evaluates dynamic industry peer rankings from precomputed fundamental features.
    """

    BENCHMARK_METRICS = [
        ("roe", "Return on Equity (ROE)", "higher_better"),
        ("roce", "Return on Capital Employed (ROCE)", "higher_better"),
        ("roic", "Return on Invested Capital (ROIC)", "higher_better"),
        ("ebitda_margin", "EBITDA Margin", "higher_better"),
        ("pat_margin", "Net Profit (PAT) Margin", "higher_better"),
        ("revenue_yoy_growth", "Revenue YoY Growth", "higher_better"),
        ("debt_to_equity", "Debt to Equity Ratio", "lower_better"),
        ("pe_ratio", "Price to Earnings (P/E)", "valuation"),
        ("ev_to_ebitda", "EV / EBITDA", "valuation"),
    ]

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self._connection = connection

    @property
    def connection(self):
        if self._connection is None:
            self._connection = get_connection()
        return self._connection

    def benchmark_company(
        self,
        company_id: int,
        industry_id: Optional[int],
        industry_name: str,
        as_of_date: Optional[date] = None,
    ) -> PeerBenchmarkAnalysis:
        """
        Benchmark the company against its industry peers using latest annual records.
        """
        pit_date = effective_as_of(as_of_date)
        avail = financials_available_sql("period_end_date")
        cursor = self.connection.cursor()
        try:
            # If industry_id is null, fallback to sector peers or all companies
            if industry_id:
                query = """
                    SELECT 
                        c.company_id, c.symbol, c.company_name,
                        ff.roe, ff.roce, ff.roic, ff.ebitda_margin, ff.pat_margin,
                        ff.revenue_yoy_growth, ff.debt_to_equity, ff.pe_ratio, ff.ev_to_ebitda
                    FROM fundamental_features ff
                    JOIN companies c ON ff.company_id = c.company_id
                    WHERE c.industry_id = %s
                      AND ff.period_type = 'annual'
                      AND (ff.company_id, ff.period_end_date) IN (
                          SELECT company_id, MAX(period_end_date)
                          FROM fundamental_features
                          WHERE period_type = 'annual' AND {avail}
                          GROUP BY company_id
                      );
                """.format(avail=avail)
                cursor.execute(query, (industry_id, pit_date))
            else:
                query = """
                    SELECT 
                        c.company_id, c.symbol, c.company_name,
                        ff.roe, ff.roce, ff.roic, ff.ebitda_margin, ff.pat_margin,
                        ff.revenue_yoy_growth, ff.debt_to_equity, ff.pe_ratio, ff.ev_to_ebitda
                    FROM fundamental_features ff
                    JOIN companies c ON ff.company_id = c.company_id
                    WHERE ff.period_type = 'annual'
                      AND (ff.company_id, ff.period_end_date) IN (
                          SELECT company_id, MAX(period_end_date)
                          FROM fundamental_features
                          WHERE period_type = 'annual' AND {avail}
                          GROUP BY company_id
                      )
                    LIMIT 50;
                """.format(avail=avail)
                cursor.execute(query, (pit_date,))

            cols = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()

            if not rows:
                return PeerBenchmarkAnalysis(
                    peer_group_name=industry_name or "General Peers",
                    peer_count=0,
                    peers_list=[],
                    metric_comparisons=[],
                    competitive_advantage_summary="Peer benchmarking data unavailable.",
                )

            df_peers = pd.DataFrame(rows, columns=cols)
            return self.calculate_rankings_from_df(df_peers, company_id, industry_name)
        finally:
            cursor.close()

    @classmethod
    def calculate_rankings_from_df(
        cls,
        df_peers: pd.DataFrame,
        target_company_id: int,
        industry_name: str,
        as_of_date: Optional[date] = None,
    ) -> PeerBenchmarkAnalysis:
        """
        Calculate percentile ranks and summaries from a peer DataFrame.
        """
        target_row = df_peers[df_peers["company_id"] == target_company_id]
        if target_row.empty:
            target_data = pd.Series()
        else:
            target_data = target_row.iloc[0]

        peer_symbols = df_peers["symbol"].tolist()
        peer_count = len(df_peers)
        comparisons: List[PeerMetricComparison] = []
        strengths = []

        for key, label, direction in cls.BENCHMARK_METRICS:
            if key not in df_peers.columns:
                continue

            vals = df_peers[key].dropna().astype(float).values
            target_val = target_data.get(key)
            if target_val is not None and not pd.isna(target_val):
                target_val = float(target_val)
            else:
                target_val = None

            if len(vals) == 0:
                continue

            median_val = float(np.median(vals))
            mean_val = float(np.mean(vals))
            min_val = float(np.min(vals))
            max_val = float(np.max(vals))

            # Calculate Percentile Rank (0 to 100)
            if target_val is not None and len(vals) > 1:
                if direction == "lower_better":
                    # Lower debt is better -> higher percentile
                    rank = float(np.mean(vals >= target_val)) * 100.0
                else:
                    rank = float(np.mean(vals <= target_val)) * 100.0
                rank = round(rank, 1)

                if rank >= 85.0:
                    pos_text = "Top Decile (Industry Leading)"
                    if direction == "higher_better":
                        strengths.append(label)
                elif rank >= 60.0:
                    pos_text = "Above Industry Median"
                elif rank >= 40.0:
                    pos_text = "In-Line with Industry Median"
                elif rank >= 15.0:
                    pos_text = "Below Industry Median"
                else:
                    pos_text = "Bottom Decile (Laggard)"
            else:
                rank = None
                pos_text = "N/A"

            comparisons.append(
                PeerMetricComparison(
                    metric_key=key,
                    metric_label=label,
                    company_value=round(target_val, 4) if target_val is not None else None,
                    peer_median=round(median_val, 4),
                    peer_mean=round(mean_val, 4),
                    peer_min=round(min_val, 4),
                    peer_max=round(max_val, 4),
                    percentile_rank=rank,
                    relative_position=pos_text,
                )
            )

        if strengths:
            comp_summary = f"Industry-leading positioning in {', '.join(strengths[:3])} relative to {peer_count} sector peers."
        else:
            comp_summary = f"Competitive positioning closely aligns with {industry_name} industry peer medians."

        return PeerBenchmarkAnalysis(
            peer_group_name=industry_name or "Industry Peers",
            peer_count=peer_count,
            peers_list=peer_symbols,
            metric_comparisons=comparisons,
            competitive_advantage_summary=comp_summary,
        )

    def close(self):
        if not self._external_conn and self._connection:
            self._connection.close()
