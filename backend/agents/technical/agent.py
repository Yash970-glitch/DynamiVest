"""
Technical Analysis Agent - Master Orchestrator

Coordinates technical data extraction, deterministic indicator analysis, market structure,
pattern relationship modeling, Kronos probabilistic price path forecasting, and evidence synthesis.

Strict Guardrail:
Does NOT make final Buy/Sell/Hold or portfolio allocation decisions.
Provides probabilistic evidence and structured chartable payloads for the Reasoning Agent.
"""

from datetime import datetime, date
from typing import Optional, Dict, Any, List
import pandas as pd
import numpy as np

from backend.database.connection import get_connection
from backend.agents.technical.schema import (
    SecurityInfo,
    TechnicalAnalysisReport,
    TechnicalSynthesis,
    ChartDataSeries,
)
import logging
from backend.agents.technical.deterministic import DeterministicTechnicalAnalyzer
from backend.agents.technical.market_structure import MarketStructureAnalyzer
from backend.agents.technical.pattern_model import PatternRelationshipModel
from backend.agents.technical.kronos_engine import KronosEngine
from backend.agents.technical.calibration import SelfLearningCalibrator
from backend.agents.common.evidence_store import AgentEvidenceStore

logger = logging.getLogger(__name__)


class TechnicalAnalysisAgent:
    """
    Technical Analysis Agent for DynamiVest.
    Produces quantitative, evidence-based technical analysis reports.
    """

    DeterministicTechnicalAnalyzer = DeterministicTechnicalAnalyzer
    MarketStructureAnalyzer = MarketStructureAnalyzer
    PatternRelationshipModel = PatternRelationshipModel

    def __init__(self, connection=None):
        self._external_conn = connection is not None
        self.connection = connection or get_connection()
        self.kronos_engine = KronosEngine()
        self.calibrator = SelfLearningCalibrator(connection=self.connection)
        self.evidence_store = AgentEvidenceStore(connection=self.connection)

    def analyze(
        self,
        symbol: str,
        timeframe: str = "1d",
        forecast_horizon_days: int = 21,
    ) -> Optional[TechnicalAnalysisReport]:
        """
        Run end-to-end technical analysis for a given company symbol.
        """
        clean_sym = symbol.strip().upper()
        norm_query = "".join(c for c in clean_sym.lower() if c.isalnum())

        cursor = self.connection.cursor()
        try:
            # 1. Resolve Company
            cursor.execute(
                """
                SELECT company_id, symbol, company_name
                FROM companies
                WHERE UPPER(symbol) = %s
                   OR symbol ILIKE %s
                   OR company_name ILIKE %s
                   OR LOWER(REPLACE(REPLACE(company_name, ' ', ''), '-', '')) ILIKE %s
                   OR LOWER(REPLACE(REPLACE(symbol, ' ', ''), '-', '')) ILIKE %s
                ORDER BY 
                    CASE 
                        WHEN UPPER(symbol) = %s THEN 0
                        WHEN LOWER(REPLACE(symbol, ' ', '')) = %s THEN 1
                        WHEN LOWER(REPLACE(company_name, ' ', '')) ILIKE %s THEN 2
                        ELSE 3
                    END, 
                    company_id ASC
                LIMIT 1;
                """,
                (clean_sym, f"%{clean_sym}%", f"%{clean_sym}%", f"%{norm_query}%", f"%{norm_query}%", clean_sym, norm_query, f"%{norm_query}%"),
            )
            company_row = cursor.fetchone()
            if not company_row:
                return None

            company_id, resolved_symbol, company_name = company_row

            # 2. Fetch Price History
            cursor.execute(
                """
                SELECT candle_datetime, open_price, high_price, low_price, close_price, volume
                FROM price_history
                WHERE company_id = %s AND timeframe = %s
                ORDER BY candle_datetime ASC;
                """,
                (company_id, timeframe),
            )
            price_rows = cursor.fetchall()
            if not price_rows:
                return None

            df_prices = pd.DataFrame(
                price_rows,
                columns=["candle_datetime", "open_price", "high_price", "low_price", "close_price", "volume"],
            )

            # 3. Fetch Technical Features
            cursor.execute(
                """
                SELECT *
                FROM technical_features
                WHERE company_id = %s AND timeframe = %s
                ORDER BY feature_datetime ASC;
                """,
                (company_id, timeframe),
            )
            feat_cols = [desc[0] for desc in cursor.description]
            feat_rows = cursor.fetchall()

            if not feat_rows:
                # If features are not precomputed, compute basic defaults
                df_features = pd.DataFrame()
            else:
                df_features = pd.DataFrame(feat_rows, columns=feat_cols)

            if df_features.empty:
                return None

        finally:
            cursor.close()

        # 4. Run Analytical Components
        # A. Deterministic Technical Analyzer
        tech_state, ind_evidence = DeterministicTechnicalAnalyzer.analyze(df_features, df_prices)

        # B. Market Structure & S&R
        structure = MarketStructureAnalyzer.analyze(df_prices, lookback_candles=126)

        # C. Pattern Relationship Model
        pattern_res = PatternRelationshipModel.analyze(df_features, df_prices, sequence_len=10, top_k=15)

        # D. Kronos Probabilistic Price Path Forecast with Self-Learning Calibration
        calibrated_params = self.calibrator.get_calibrated_parameters(symbol=resolved_symbol)
        kronos_res = self.kronos_engine.forecast(
            df_prices,
            horizon_days=forecast_horizon_days,
            temperature=calibrated_params.get("temperature"),
            interval_multiplier=calibrated_params.get("interval_multiplier", 1.0),
        )

        # 5. Build Synthesis & Conflict Analysis
        synthesis = self._synthesize_evidence(
            tech_state=tech_state,
            ind_evidence=ind_evidence,
            structure=structure,
            pattern_res=pattern_res,
            kronos_res=kronos_res,
        )

        # 6. Build Machine-Readable Chart Data Payload (Last 120 candles)
        chart_data = self._build_chart_data(df_prices, df_features, structure, kronos_res)

        # 7. Security Info
        last_close = float(df_prices["close_price"].iloc[-1])
        start_date = pd.to_datetime(df_prices["candle_datetime"].iloc[0]).date()
        end_date = pd.to_datetime(df_prices["candle_datetime"].iloc[-1]).date()

        sec_info = SecurityInfo(
            symbol=resolved_symbol,
            company_name=company_name,
            company_id=company_id,
            timeframe=timeframe,
            analysis_timestamp=datetime.now(),
            data_start_date=start_date,
            data_end_date=end_date,
            last_close_price=round(last_close, 2),
        )

        report = TechnicalAnalysisReport(
            security_info=sec_info,
            technical_state=tech_state,
            indicator_evidence=ind_evidence,
            market_structure=structure,
            pattern_relationship=pattern_res,
            kronos_forecast=kronos_res,
            synthesis=synthesis,
            chart_data=chart_data,
        )

        # Persist machine-readable snapshot to AgentEvidenceStore
        try:
            feat_col = "feature_datetime" if "feature_datetime" in df_features.columns else "feature_date" if "feature_date" in df_features.columns else None
            last_feat_date = pd.to_datetime(df_features[feat_col].iloc[-1]).date() if (feat_col and not df_features.empty) else None
            self.evidence_store.save_analysis(
                entity_id=resolved_symbol,
                agent_type="TECHNICAL",
                structured_output=report.to_dict(),
                data_as_of=end_date,
                company_id=company_id,
                entity_type="COMPANY",
                agent_version="1.0",
                confidence_score=0.85,
                input_lineage={
                    "price_data_latest": str(end_date),
                    "candle_count": len(df_prices),
                    "features_latest": str(last_feat_date) if last_feat_date else None,
                    "forecast_horizon_days": forecast_horizon_days,
                    "model": "kronos-v1",
                },
            )
        except Exception as ex:
            logger.warning("Failed to persist technical analysis to evidence store: %s", ex)

        return report

    def _synthesize_evidence(
        self,
        tech_state,
        ind_evidence,
        structure,
        pattern_res,
        kronos_res,
    ) -> TechnicalSynthesis:
        """
        Synthesize agreement, identify conflicts, evaluate risks, and assess uncertainty.
        """
        supporting: List[str] = []
        conflicts: List[str] = []
        risks: List[str] = []

        # 1. Trend & EMA Evidence
        if "Bullish Alignment" in ind_evidence.ema_stack_order:
            supporting.append("Strong multi-timeframe EMA alignment (Price > EMA20 > EMA50 > EMA200).")
        elif "Bearish Alignment" in ind_evidence.ema_stack_order:
            supporting.append("Consistent downward EMA alignment (Price < EMA20 < EMA50 < EMA200).")
        else:
            conflicts.append("EMA stack order is mixed, indicating a transitional or consolidating market phase.")

        # 2. RSI & Momentum Evidence
        if ind_evidence.rsi_14 is not None:
            if ind_evidence.rsi_14 > 70:
                risks.append(f"RSI-14 is in overbought territory ({ind_evidence.rsi_14:.1f}), posing near-term pullback risk.")
            elif ind_evidence.rsi_14 < 30:
                risks.append(f"RSI-14 is severely oversold ({ind_evidence.rsi_14:.1f}), reflecting strong selling momentum.")
            elif ind_evidence.rsi_14 >= 55:
                supporting.append(f"Positive momentum sustained with RSI-14 at {ind_evidence.rsi_14:.1f}.")

        # 3. MACD
        if "Expanding Bullish" in ind_evidence.macd_regime:
            supporting.append("MACD histogram is positive and expanding, confirming buying pressure.")
        elif "Contracting Bullish" in ind_evidence.macd_regime:
            conflicts.append("MACD histogram is contracting, signaling decelerating upward momentum.")
        elif "Expanding Bearish" in ind_evidence.macd_regime:
            supporting.append("MACD histogram is negative and widening, confirming downward pressure.")

        # 4. Pattern Model vs Kronos Agreement
        pattern_bullish = pattern_res.probability_upward_20d >= 0.55
        kronos_bullish = kronos_res.expected_forward_return_pct > 0.0

        if pattern_bullish and kronos_bullish:
            supporting.append(
                f"Pattern Model ({pattern_res.probability_upward_20d*100:.0f}% upward prob) agrees with Kronos forecast (+{kronos_res.expected_forward_return_pct:.2f}% median trajectory)."
            )
        elif not pattern_bullish and not kronos_bullish:
            supporting.append(
                f"Pattern Model ({pattern_res.probability_downward_20d*100:.0f}% downward prob) aligns with Kronos downside projection ({kronos_res.expected_forward_return_pct:.2f}%)."
            )
        else:
            conflicts.append(
                f"Divergence between Pattern Model (P(Up)={pattern_res.probability_upward_20d*100:.0f}%) and Kronos Forecast ({kronos_res.expected_forward_return_pct:+.2f}% expected return)."
            )

        # 5. Support / Resistance Proximity
        if structure.nearest_resistance and structure.distance_to_nearest_resistance_pct is not None:
            if structure.distance_to_nearest_resistance_pct < 2.5:
                risks.append(
                    f"Price is trading within {structure.distance_to_nearest_resistance_pct:.1f}% of major overhead resistance (₹{structure.nearest_resistance:.2f})."
                )
        if structure.nearest_support and structure.distance_to_nearest_support_pct is not None:
            if structure.distance_to_nearest_support_pct < 2.5:
                supporting.append(
                    f"Price is testing key support at ₹{structure.nearest_support:.2f} ({structure.distance_to_nearest_support_pct:.1f}% away)."
                )

        # 6. Overall Technical Bias
        bullish_score = 0
        if "Uptrend" in tech_state.trend_state:
            bullish_score += 2
        if "Bullish" in tech_state.momentum_regime:
            bullish_score += 1
        if pattern_res.probability_upward_20d >= 0.55:
            bullish_score += 1
        if kronos_res.expected_forward_return_pct > 0:
            bullish_score += 1

        if bullish_score >= 4:
            overall_bias = "Strongly Bullish"
        elif bullish_score == 3:
            overall_bias = "Moderately Bullish"
        elif bullish_score == 2:
            overall_bias = "Neutral / Mixed"
        elif bullish_score == 1:
            overall_bias = "Moderately Bearish"
        else:
            overall_bias = "Strongly Bearish"

        # Evidence Consistency
        consistency_score = 1.0 - (len(conflicts) * 0.20)
        consistency_score = float(np.clip(consistency_score, 0.20, 1.0))

        headline = f"{tech_state.trend_state} with {tech_state.momentum_regime} momentum and {overall_bias.lower()} technical bias."
        expected_behavior = (
            f"Kronos projects a {kronos_res.expected_forward_return_pct:+.2f}% median move over the next {kronos_res.forecast_horizon_days} trading days, "
            f"with an uncertainty envelope between ₹{kronos_res.lower_bound_terminal_10th:.2f} (10th percentile) and ₹{kronos_res.upper_bound_terminal_90th:.2f} (90th percentile)."
        )
        uncertainty_desc = (
            f"Forecast dispersion score: {kronos_res.uncertainty_score:.2f}/1.00. "
            f"{'High confidence with tight projection band.' if kronos_res.uncertainty_score < 0.35 else 'Moderate uncertainty due to market volatility.' if kronos_res.uncertainty_score < 0.65 else 'Substantial uncertainty with wide confidence intervals.'}"
        )

        return TechnicalSynthesis(
            headline_condition=headline,
            supporting_evidence=supporting,
            conflicting_evidence=conflicts,
            expected_future_behavior=expected_behavior,
            key_technical_risks=risks if risks else ["No acute technical breakdown or overbought triggers detected."],
            uncertainty_assessment=uncertainty_desc,
            overall_technical_bias=overall_bias,
            evidence_consistency_score=round(consistency_score, 2),
        )

    def _build_chart_data(
        self,
        df_prices: pd.DataFrame,
        df_features: pd.DataFrame,
        structure,
        kronos_res,
        window: int = 120,
    ) -> ChartDataSeries:
        """
        Assemble machine-readable data arrays for frontend candlestick and indicator rendering.
        """
        tail_prices = df_prices.tail(window).copy().reset_index(drop=True)
        dates = [str(d)[:10] for d in tail_prices["candle_datetime"].values]
        opens = [round(float(v), 2) for v in tail_prices["open_price"].values]
        highs = [round(float(v), 2) for v in tail_prices["high_price"].values]
        lows = [round(float(v), 2) for v in tail_prices["low_price"].values]
        closes = [round(float(v), 2) for v in tail_prices["close_price"].values]
        vols = [round(float(v), 0) for v in tail_prices["volume"].values]

        # Calculate EMA series if available
        closes_s = tail_prices["close_price"].astype(float)
        ema20_s = closes_s.ewm(span=20, adjust=False).mean()
        ema50_s = closes_s.ewm(span=50, adjust=False).mean()
        ema200_s = closes_s.ewm(span=200, adjust=False).mean()

        ema20_vals = [round(float(v), 2) if not np.isnan(v) else None for v in ema20_s.values]
        ema50_vals = [round(float(v), 2) if not np.isnan(v) else None for v in ema50_s.values]
        ema200_vals = [round(float(v), 2) if not np.isnan(v) else None for v in ema200_s.values]

        # Forecast Series
        f_dates = [p.forecast_date for p in kronos_res.forecast_path]
        f_path = [p.predicted_close for p in kronos_res.forecast_path]
        f_lower = [p.lower_bound_10th for p in kronos_res.forecast_path]
        f_upper = [p.upper_bound_90th for p in kronos_res.forecast_path]

        # Support & Resistance Lines
        support_lines = [z.price_high for z in structure.support_zones[:3]]
        resistance_lines = [z.price_low for z in structure.resistance_zones[:3]]

        return ChartDataSeries(
            dates=dates,
            open_prices=opens,
            high_prices=highs,
            low_prices=lows,
            close_prices=closes,
            volumes=vols,
            ema20=ema20_vals,
            ema50=ema50_vals,
            ema200=ema200_vals,
            forecast_dates=f_dates,
            forecast_path=f_path,
            forecast_lower_band=f_lower,
            forecast_upper_band=f_upper,
            support_lines=support_lines,
            resistance_lines=resistance_lines,
        )

    def close(self):
        if not self._external_conn and self.connection:
            self.connection.close()
