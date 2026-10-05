"""
Sector Rotation Engine - Relative Rotation Framework (RRG)

Analyzes sector rotation dynamics relative to the NIFTY 500 benchmark:
1. Relative Strength Ratio (RS-Ratio): Sector price relative to benchmark over 60-day smoothing
2. Relative Momentum (RS-Momentum): Velocity & acceleration of relative strength
3. Quadrant Classification:
   - Leading: Outperforming with positive momentum
   - Emerging (Improving): Inflecting upward from underperformance
   - Weakening: Outperforming but momentum decelerating
   - Lagging: Underperforming with negative momentum
4. Category Breakdown:
   - Current Leader: Dominant relative strength and top rank
   - Emerging Leader: Accelerating relative momentum and climbing in rank
   - Weakening Leader: Momentum fading from peak
   - Laggard: Persistent relative weakness
"""

from typing import List, Dict, Tuple, Optional
import numpy as np
import pandas as pd
from backend.agents.market_sentiment.schema import SectorRotationQuadrant


class SectorRotationEngine:
    """Evaluates relative sector leadership and rotation lifecycle stages."""

    SECTOR_METADATA = {
        "NIFAUT": "Nifty Auto",
        "NIFBAN": "Nifty Bank",
        "NIFENE": "Nifty Energy",
        "NIFFINSER": "Nifty Financial Services",
        "NIFFMC": "Nifty FMCG",
        "NIFINF": "Nifty Infrastructure",
        "NIFIT": "Nifty IT",
        "NIFMET": "Nifty Metal",
        "NIFPHA": "Nifty Pharma",
        "NIFREA": "Nifty Realty",
        "NIFMID100": "Nifty Midcap 100",
    }

    def __init__(self):
        pass

    def evaluate_rotation(
        self,
        prices_df: pd.DataFrame,
        benchmark_symbol: str = "NIF500",
        as_of_date: Optional[pd.Timestamp] = None,
    ) -> List[SectorRotationQuadrant]:
        """
        Evaluates sector rotation relative to the benchmark index (NIF500 or NIF50 fallback).
        """
        df = prices_df.copy()
        if as_of_date is not None:
            df = df.loc[df.index <= as_of_date]

        # Check benchmark availability
        if benchmark_symbol not in df.columns or len(df[benchmark_symbol].dropna()) < 60:
            if "NIF50" in df.columns and len(df["NIF50"].dropna()) >= 60:
                benchmark_symbol = "NIF50"
            else:
                return []

        benchmark_series = df[benchmark_symbol].dropna()

        candidate_sectors = [
            s for s in self.SECTOR_METADATA.keys()
            if s in df.columns and len(df[s].dropna()) >= 60
        ]

        if not candidate_sectors:
            return []

        sector_results = []

        for sym in candidate_sectors:
            s_series = df[sym].dropna()
            aligned = pd.concat([s_series, benchmark_series], axis=1, join="inner").dropna()
            if len(aligned) < 60:
                continue

            sec_p = aligned.iloc[:, 0]
            bmk_p = aligned.iloc[:, 1]

            # Relative Strength series
            rs = sec_p / bmk_p

            # RS-Ratio: normalized around 100 based on 60-day moving average
            rs_sma60 = rs.rolling(window=min(60, len(rs)), min_periods=10).mean()
            rs_ratio = (rs / rs_sma60) * 100.0

            # RS-Momentum: rate of change of RS-Ratio relative to its 10-day moving average
            rs_mom_sma10 = rs_ratio.rolling(window=10, min_periods=3).mean()
            rs_momentum = (rs_ratio / rs_mom_sma10) * 100.0

            curr_rs_ratio = float(rs_ratio.iloc[-1])
            curr_rs_mom = float(rs_momentum.iloc[-1])

            # Momentum acceleration: 10-day difference of momentum
            prev_rs_mom = float(rs_momentum.iloc[-10]) if len(rs_momentum) >= 10 else 100.0
            momentum_accel = curr_rs_mom - prev_rs_mom

            # Leadership Score (0 to 100)
            leadership_score = min(
                100.0,
                max(0.0, (curr_rs_ratio - 90.0) * 2.5 + (curr_rs_mom - 95.0) * 5.0)
            )

            # Historical 20-day ago leadership score for rank migration
            if len(rs_ratio) >= 20 and len(rs_momentum) >= 20:
                past_rs_ratio = float(rs_ratio.iloc[-20])
                past_rs_mom = float(rs_momentum.iloc[-20])
                past_leadership = min(
                    100.0,
                    max(0.0, (past_rs_ratio - 90.0) * 2.5 + (past_rs_mom - 95.0) * 5.0)
                )
            else:
                past_leadership = leadership_score

            # Quadrant classification
            if curr_rs_ratio >= 100.0 and curr_rs_mom >= 100.0:
                quadrant = "Leading"
                summary = "Outperforming benchmark with expanding momentum; strong institutional flows."
            elif curr_rs_ratio >= 100.0 and curr_rs_mom < 100.0:
                quadrant = "Weakening"
                summary = "Relative outperformance persists but momentum is decelerating; watch for profit-taking."
            elif curr_rs_ratio < 100.0 and curr_rs_mom >= 100.0:
                quadrant = "Emerging (Improving)"
                summary = "Inflecting upward from underperformance; candidate for emerging leadership rotation."
            else:
                quadrant = "Lagging"
                summary = "Underperforming benchmark with negative relative momentum."

            sector_name = self.SECTOR_METADATA.get(sym, sym)
            sector_results.append({
                "symbol": sym,
                "name": sector_name,
                "rs_ratio": round(curr_rs_ratio, 2),
                "momentum_accel": round(momentum_accel, 2),
                "quadrant": quadrant,
                "leadership_score": round(leadership_score, 1),
                "past_leadership": past_leadership,
                "summary": summary,
            })

        if not sector_results:
            return []

        # Rank current leadership (1 = highest)
        sector_results.sort(key=lambda x: x["leadership_score"], reverse=True)
        for i, s in enumerate(sector_results):
            s["current_rank"] = i + 1

        # Rank past leadership
        past_sorted = sorted(sector_results, key=lambda x: x["past_leadership"], reverse=True)
        for i, s in enumerate(past_sorted):
            s["previous_rank"] = i + 1
            s["rank_change"] = s["previous_rank"] - s["current_rank"]

        # Assign explicit Categories
        final_quadrants: List[SectorRotationQuadrant] = []
        for s in sector_results:
            rank_change = s["rank_change"]
            quadrant = s["quadrant"]
            current_rank = s["current_rank"]

            if quadrant == "Leading" and current_rank <= 4:
                category = "Current Leader"
            elif (quadrant == "Emerging (Improving)" and rank_change > 0) or (quadrant == "Leading" and rank_change > 0):
                category = "Emerging Leader"
            elif quadrant == "Weakening":
                category = "Weakening Leader"
            else:
                category = "Laggard"

            final_quadrants.append(
                SectorRotationQuadrant(
                    sector_symbol=s["symbol"],
                    sector_name=s["name"],
                    relative_strength_ratio=s["rs_ratio"],
                    momentum_acceleration=s["momentum_accel"],
                    quadrant=quadrant,
                    category=category,
                    leadership_score=s["leadership_score"],
                    current_rank=current_rank,
                    previous_rank=s["previous_rank"],
                    rank_change=rank_change,
                    lifecycle_stage_summary=s["summary"],
                )
            )

        return final_quadrants
