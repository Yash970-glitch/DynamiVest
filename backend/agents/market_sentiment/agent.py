"""
Market Sentiment & Intelligence Agent - Master Orchestrator

Coordinates quantitative engines to produce a unified, non-decision market intelligence report:
1. Loads & aligns multi-asset price histories from PostgreSQL
2. Executes MarketRegimeEngine, CrossAssetEngine, SectorRotationEngine, SectorPredictionEngine, AnalogueEngine
3. Generates ExecutiveMarketSynthesis resolving internal divergences for the downstream Reasoning Agent
4. Formats clean, deterministic MarketSentimentReport
"""

from datetime import datetime, date
from typing import Dict, Any, List, Optional
import pandas as pd
import numpy as np

from backend.database.connection import get_connection
from backend.agents.market_sentiment.schema import (
    MarketSentimentReport,
    MarketRegimeState,
    CrossAssetSpillover,
    SectorRotationQuadrant,
    SectorForwardBias,
    HistoricalMarketAnalogue,
    ExecutiveMarketSynthesis,
)
import logging
from backend.agents.market_sentiment.regime_engine import MarketRegimeEngine
from backend.agents.market_sentiment.cross_asset_engine import CrossAssetEngine
from backend.agents.market_sentiment.sector_rotation_engine import SectorRotationEngine
from backend.agents.market_sentiment.sector_prediction_engine import SectorPredictionEngine
from backend.agents.market_sentiment.analogue_engine import AnalogueEngine
from backend.agents.common.evidence_store import AgentEvidenceStore

logger = logging.getLogger(__name__)


class _SkipPersist(Exception):
    pass


class MarketSentimentAgent:
    """Master Market Intelligence & Sentiment Agent."""

    def __init__(self):
        self.regime_engine = MarketRegimeEngine()
        self.cross_asset_engine = CrossAssetEngine()
        self.rotation_engine = SectorRotationEngine()
        self.prediction_engine = SectorPredictionEngine()
        self.analogue_engine = AnalogueEngine()
        self.evidence_store = AgentEvidenceStore()

    def run_analysis(
        self,
        as_of_date: Optional[date] = None,
        prices_df: Optional[pd.DataFrame] = None,
    ) -> MarketSentimentReport:
        """
        Executes full market intelligence analysis pipeline.
        If prices_df is None, queries the PostgreSQL database.
        """
        data_quality_notes = []
        # Only analyses built from the database are persisted; caller-supplied
        # frames (tests, simulations) must never overwrite the shared MARKET evidence.
        persist = prices_df is None

        if prices_df is None:
            prices_df, notes = self.fetch_aligned_market_data(as_of_date)
            data_quality_notes.extend(notes)
        else:
            if as_of_date is not None:
                as_of_ts = pd.Timestamp(as_of_date)
                prices_df = prices_df.loc[prices_df.index <= as_of_ts]

        if prices_df.empty or len(prices_df) < 30:
            raise ValueError("Insufficient market price history to execute Market Sentiment analysis.")

        latest_date = prices_df.index[-1].date() if isinstance(prices_df.index[-1], pd.Timestamp) else as_of_date or date.today()

        # Identify sectoral symbols present in data
        sector_candidates = [
            "NIFAUT", "NIFBAN", "NIFENE", "NIFFINSER", "NIFFMC",
            "NIFINF", "NIFIT", "NIFMET", "NIFPHA", "NIFREA", "NIFMID100"
        ]
        available_sectors = [s for s in sector_candidates if s in prices_df.columns]

        # 1. Evaluate Market Regime & Factor Decomposition
        regime_state = self.regime_engine.evaluate_regime(
            prices_df=prices_df,
            sector_symbols=available_sectors,
        )

        # 2. Evaluate Cross-Asset Spillovers & Directional Transmission
        spillovers = self.cross_asset_engine.evaluate_spillovers(
            prices_df=prices_df,
        )
        sys_connectedness, shock_transmitters, shock_receivers = self.cross_asset_engine.evaluate_system_connectedness(
            prices_df=prices_df,
        )

        # 3. Evaluate Sector Rotation & Categories (RRG)
        rotation_quadrants = self.rotation_engine.evaluate_rotation(
            prices_df=prices_df,
            benchmark_symbol="NIF500" if "NIF500" in prices_df.columns else "NIF50",
        )

        # 4. Predict Sector Forward Bias & Calibrated Win Rates (20D Swing Horizon)
        biases_20d = self.prediction_engine.evaluate_probabilities(
            sector_quadrants=rotation_quadrants,
            regime_state=regime_state,
            spillovers=spillovers,
            horizon_days=20,
        )

        # 5. Find Historical Multi-Asset Analogues
        analogues = self.analogue_engine.find_analogues(
            prices_df=prices_df,
            top_n=3,
        )

        # 6. Executive Strategic Synthesis
        synthesis = self._build_executive_synthesis(
            regime_state=regime_state,
            spillovers=spillovers,
            quadrants=rotation_quadrants,
            biases=biases_20d,
            analogues=analogues,
        )

        report = MarketSentimentReport(
            analysis_date=latest_date,
            market_regime=regime_state,
            cross_asset_spillovers=spillovers,
            sector_rotation=rotation_quadrants,
            sector_forward_bias_20d=biases_20d,
            historical_analogues=analogues,
            synthesis=synthesis,
            system_connectedness_pct=sys_connectedness,
            net_shock_transmitters=shock_transmitters,
            net_shock_receivers=shock_receivers,
            data_quality_notes=data_quality_notes,
            analysis_timestamp=datetime.now(),
        )

        try:
            if not persist:
                raise _SkipPersist()
            self.evidence_store.save_analysis(
                entity_id="MARKET",
                agent_type="MARKET_INTELLIGENCE",
                structured_output=report.to_dict(),
                data_as_of=latest_date,
                entity_type="MARKET",
                agent_version="1.0",
                confidence_score=regime_state.regime_confidence,
                input_lineage={
                    "analysis_date": str(latest_date),
                    "regime_name": regime_state.regime_name,
                    "trend_score": regime_state.trend_score,
                    "system_connectedness_pct": sys_connectedness,
                },
                pit_as_of=as_of_date,
            )
        except _SkipPersist:
            pass
        except Exception as ex:
            logger.warning("Failed to persist market intelligence to evidence store: %s", ex)

        return report

    def fetch_aligned_market_data(
        self, as_of_date: Optional[date] = None
    ) -> tuple[pd.DataFrame, List[str]]:
        """
        Fetches historical daily close prices for Indian indices and macro assets from DB.
        Pivots and aligns timestamps via forward filling cross-market gaps.
        """
        notes = []
        conn = get_connection()
        try:
            cur = conn.cursor()
            date_filter = ""
            params = []
            if as_of_date is not None:
                date_filter = "AND p.candle_datetime::date <= %s"
                params.append(as_of_date)

            query = f"""
                SELECT 
                    m.index_symbol,
                    p.candle_datetime::date as candle_date,
                    p.close_price
                FROM index_price_history p
                JOIN market_indexes m ON p.index_id = m.index_id
                WHERE p.timeframe = '1d'
                {date_filter}
                ORDER BY p.candle_datetime ASC;
            """
            cur.execute(query, params)
            rows = cur.fetchall()

            if not rows:
                notes.append("No price history records found in index_price_history.")
                return pd.DataFrame(), notes

            df_raw = pd.DataFrame(rows, columns=["symbol", "date", "close"])
            df_raw["date"] = pd.to_datetime(df_raw["date"])
            df_raw["close"] = pd.to_numeric(df_raw["close"], errors="coerce")

            pivoted = df_raw.pivot(index="date", columns="symbol", values="close")
            pivoted = pivoted.sort_index()

            # Anchor analysis date to the latest available benchmark equity candle (NIF50)
            if "NIF50" in pivoted.columns:
                nifty_valid = pivoted["NIF50"].dropna()
                if not nifty_valid.empty:
                    benchmark_latest = nifty_valid.index[-1]
                    pivoted = pivoted.loc[pivoted.index <= benchmark_latest]
                    notes.append(f"Synchronized analysis horizon to Indian benchmark candle date: {benchmark_latest.strftime('%Y-%m-%d')}")

            # Clean forward fill up to 3 non-trading day calendar offsets
            pivoted = pivoted.ffill(limit=3)

            valid_cols = [c for c in pivoted.columns if pivoted[c].dropna().count() >= 30]
            dropped_cols = set(pivoted.columns) - set(valid_cols)
            if dropped_cols:
                notes.append(f"Excluded symbols with insufficient history: {list(dropped_cols)}")

            pivoted = pivoted[valid_cols]
            notes.append(f"Successfully aligned {len(valid_cols)} instruments across {len(pivoted)} sessions.")
            return pivoted, notes

        finally:
            conn.close()

    def _build_executive_synthesis(
        self,
        regime_state: MarketRegimeState,
        spillovers: List[CrossAssetSpillover],
        quadrants: List[SectorRotationQuadrant],
        biases: List[SectorForwardBias],
        analogues: List[HistoricalMarketAnalogue],
    ) -> ExecutiveMarketSynthesis:
        """Synthesizes structured strategic context resolving internal market divergences."""
        regime_name = regime_state.regime_name
        factors = regime_state.evidence_breakdown

        # Determine Primary Bias
        if regime_name == "Bullish Expansion":
            primary_bias = "Risk-On Aggressive"
        elif regime_name == "Bullish Consolidation / Rotational":
            primary_bias = "Selective Sector Rotation"
        elif regime_name == "Volatile Pullback":
            primary_bias = "Orderly Pullback / Buy Dips"
        else:
            primary_bias = "Capital Preservation"

        # Trend & Breadth Assessments
        t_score = regime_state.trend_score
        b_score = regime_state.breadth_score
        v_score = regime_state.volatility_score
        breadth_above = factors.get("sectors_above_50ema_pct", 50.0)

        trend_eval = (
            f"Benchmark in sustained uptrend (Trend: {t_score:.0f}/100) above key moving averages."
            if t_score >= 60.0
            else f"Benchmark pausing in consolidation/orderly pullback (Trend: {t_score:.0f}/100) near 50 EMA."
        )

        breadth_eval = (
            f"Sector participation is robust ({breadth_above:.0f}% of sectors > 50 EMA, Breadth Score: {b_score:.0f}/100), confirming broad market support."
            if breadth_above >= 60.0
            else f"Narrow sector participation ({breadth_above:.0f}% of sectors > 50 EMA); stock dispersion elevated."
        )

        # Macro transmission highlights
        stress_notes = []
        for sp in spillovers:
            if abs(sp.correlation_20d) > 0.35 and sp.transmission_role == "Shock Transmitter":
                stress_notes.append(f"{sp.asset_pair} ({sp.correlation_status}, corr: {sp.correlation_20d:+.2f})")

        macro_summary = (
            f"Active macro transmission channels: {'; '.join(stress_notes)}."
            if stress_notes
            else "Macro assets (Crude, USD/INR, Gold) are currently decoupled or trading within normal baseline ranges."
        )

        # Category lists
        current_leaders = [q.sector_name for q in quadrants if q.category == "Current Leader"][:3]
        if not current_leaders:
            current_leaders = [q.sector_name for q in quadrants[:2]]

        emerging_leaders = [q.sector_name for q in quadrants if q.category == "Emerging Leader"][:3]
        if not emerging_leaders:
            emerging_leaders = [q.sector_name for q in quadrants if q.quadrant == "Emerging (Improving)"][:2]

        vulnerable = [q.sector_name for q in quadrants if q.category == "Laggard"][-3:]
        if not vulnerable:
            vulnerable = [q.sector_name for q in quadrants[-3:]]

        # Key Watchpoints
        watchpoints = [
            f"India VIX currently at {factors.get('india_vix', 15.0):.1f} (Volatility Health: {v_score:.0f}/100); monitor for spikes above 17.5.",
            f"USD/INR 20-day drift at {factors.get('usdinr_20d_return_pct', 0.0):+.2f}%; sharp depreciation > 1.0% threatens foreign institutional flows.",
            f"Crude Oil 20-day change at {factors.get('crude_oil_20d_return_pct', 0.0):+.1f}%; sustained oil surge creates input cost margin headwinds for Auto/FMCG.",
        ]

        # Invalidation Triggers
        triggers = [
            f"NIFTY 50 daily close breaking decisively below 200 EMA ({factors.get('nifty_ema_200', 'N/A')}).",
            "Sector breadth dropping below 40% (> 50 EMA).",
            "India VIX breaking above 19.5 on a daily closing basis.",
        ]

        # Conflict-resolving headline verdict
        if regime_name == "Bullish Consolidation / Rotational":
            headline = (
                f"Market operating in 'Bullish Consolidation / Rotational' state with {primary_bias} posture. "
                f"Healthy breadth ({breadth_above:.0f}%) and calm volatility confirm orderly rotation, with leadership in {', '.join(current_leaders)}."
            )
        else:
            headline = (
                f"Market operating in '{regime_name}' state with {primary_bias} posture. "
                f"Leadership concentrated in {', '.join(current_leaders)}."
            )

        return ExecutiveMarketSynthesis(
            headline_verdict=headline,
            primary_regime_bias=primary_bias,
            market_trend_assessment=trend_eval,
            market_breadth_evaluation=breadth_eval,
            macro_transmission_summary=macro_summary,
            current_leaders=current_leaders,
            emerging_leaders=emerging_leaders,
            vulnerable_sectors=vulnerable,
            key_cross_asset_watchpoints=watchpoints,
            regime_invalidation_triggers=triggers,
        )
