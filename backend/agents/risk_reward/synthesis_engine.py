"""
Risk & Reward Agent - Synthesis, Scenario & Opportunity Comparison Engine

1. Cross-Agent Signal Alignment & Disagreement Audit
2. Horizon Return Scenarios (Bull, Base, Bear)
3. Standalone Risk-Reward Attractiveness Evaluation (ATTRACTIVE, NEUTRAL, UNATTRACTIVE)
4. Peer Opportunity Comparison: Identifies superior risk-adjusted alternatives
   (same risk for higher return, or lower risk for comparable return).
"""

import logging
from typing import Dict, Any, List, Optional
import numpy as np

from backend.agents.risk_reward.schema import (
    SignalAlignmentSummary,
    ScenarioOutcome,
    ReturnScenarios,
    OpportunityAlternative,
    HistoricalRiskMetrics,
    MultiHorizonExpectedReturn,
    RiskProfileBreakdown,
    AlphaAssessment,
    RiskAdjustedMetrics,
)

logger = logging.getLogger(__name__)


class SynthesisEngine:
    """Orchestrates cross-agent signal convergence, scenario bounds, and peer comparison."""

    def evaluate_signal_alignment(
        self,
        fundamental_evidence: Optional[Dict[str, Any]],
        technical_evidence: Optional[Dict[str, Any]],
        news_evidence: Optional[Dict[str, Any]],
        market_evidence: Optional[Dict[str, Any]],
    ) -> SignalAlignmentSummary:
        """
        Audits directional consensus across Fundamental, Technical, News, and Market Intelligence.
        Explicitly surfaces divergences rather than averaging them away.
        """
        # 1. Extract directional signals
        f_sig = "Neutral"
        if fundamental_evidence:
            scorecard = fundamental_evidence.get("scorecard", {})
            grade = scorecard.get("health_grade", "B")
            f_sig = "High Fundamental Quality" if grade in ["A+", "A"] else "Fair / Moderate Quality" if grade in ["B+", "B"] else "Vulnerable / Stressed"

        t_sig = "Neutral / Mixed"
        if technical_evidence:
            synthesis = technical_evidence.get("synthesis", {})
            headline = synthesis.get("headline_condition", "")
            t_sig = "Bullish Trend" if "Uptrend" in headline or "bullish" in headline.lower() else "Bearish Trend" if "Downtrend" in headline or "bearish" in headline.lower() else "Consolidating"

        n_sig = "Neutral"
        if news_evidence:
            n_dir = news_evidence.get("dominant_direction", "NEUTRAL")
            n_sig = n_dir.replace("_", " ").title()

        m_sig = "Neutral"
        if market_evidence:
            regime = market_evidence.get("market_regime", {})
            m_sig = regime.get("regime_name", "Neutral")

        # 2. Check for conflicts
        conflicts: List[str] = []
        is_f_bullish = "High" in f_sig
        is_t_bearish = "Bearish" in t_sig or "Down" in t_sig
        is_n_negative = "Negative" in n_sig

        if is_f_bullish and is_t_bearish:
            conflicts.append("Fundamental quality is strong, but short-term Technical price action is experiencing downward pressure.")
        if is_f_bullish and is_n_negative:
            conflicts.append("Core business fundamentals are sound, but recent News catalysts introduce adverse economic friction.")
        if "Bearish" in t_sig and "Bullish" in m_sig:
            conflicts.append("Individual security technical momentum diverges negatively from the broader Bullish market regime.")

        # Alignment level
        if not conflicts:
            level = "HIGH_CONVERGENCE"
            narrative = "Specialist agents exhibit strong directional alignment across fundamental health, technical structure, and macro regime."
        elif len(conflicts) == 1:
            level = "MODERATE_ALIGNMENT"
            narrative = f"Moderate cross-signal alignment observed with isolated friction: {conflicts[0]}"
        else:
            level = "SIGNIFICANT_DIVERGENCE"
            narrative = "Substantial cross-signal divergence detected across timeframes. Downstream Reasoning Agent should treat signal conviction with caution."

        return SignalAlignmentSummary(
            fundamental_signal=f_sig,
            technical_signal=t_sig,
            news_signal=n_sig,
            market_regime_signal=m_sig,
            alignment_level=level,
            conflict_notes=conflicts,
            synthesis_narrative=narrative,
        )

    def generate_scenarios(
        self,
        multi_horizon: MultiHorizonExpectedReturn,
        historical_metrics: HistoricalRiskMetrics,
        risk_profile: RiskProfileBreakdown,
        signal_alignment: SignalAlignmentSummary,
    ) -> ReturnScenarios:
        """
        Constructs Bull, Base, and Bear scenario distributions for the 12-month horizon.
        Probabilities sum to 1.0 and reflect regime tail risk and signal divergence.
        """
        er_base = multi_horizon.long_term_12m.expected_return_pct
        vol = historical_metrics.volatility_252d
        max_dd = historical_metrics.max_drawdown

        # Calculate scenario return targets
        r_bull = round(er_base + (vol * 0.90), 2)
        r_base = round(er_base, 2)
        r_bear = round(er_base - (max(vol, max_dd * 0.5) * 1.10), 2)

        # Heuristic probability table keyed on alignment and risk score (not calibrated)
        if signal_alignment.alignment_level == "HIGH_CONVERGENCE":
            p_bull = 0.35
            p_base = 0.50
            p_bear = 0.15
        elif signal_alignment.alignment_level == "MODERATE_ALIGNMENT":
            p_bull = 0.25
            p_base = 0.50
            p_bear = 0.25
        else:
            # Significant divergence increases tail/bear probability
            p_bull = 0.20
            p_base = 0.40
            p_bear = 0.40

        # Adjust for elevated composite risk
        if risk_profile.overall_risk_score > 70.0:
            p_bear = min(0.50, p_bear + 0.10)
            p_bull = max(0.10, p_bull - 0.10)
            p_base = round(1.0 - p_bull - p_bear, 2)

        p_bull = round(p_bull, 2)
        p_base = round(p_base, 2)
        p_bear = round(p_bear, 2)

        weighted_er = round((p_bull * r_bull) + (p_base * r_base) + (p_bear * r_bear), 2)

        bull = ScenarioOutcome(
            probability=p_bull,
            expected_return_pct=r_bull,
            scenario_narrative="Full fundamental compounding and positive multiple expansion.",
            key_drivers=["Sustained ROE delivery", "Favorable industry volume growth", "Constructive market regime"],
        )
        base = ScenarioOutcome(
            probability=p_base,
            expected_return_pct=r_base,
            scenario_narrative="Median analytical expectation matching steady-state execution.",
            key_drivers=["Earnings track guidance", "Neutral valuation multiple stability"],
        )
        bear = ScenarioOutcome(
            probability=p_bear,
            expected_return_pct=r_bear,
            scenario_narrative="Downside tail realization driven by margin pressure and broader market correction.",
            key_drivers=["Cost headwinds or demand contraction", "Drawdown test towards support"],
        )

        return ReturnScenarios(
            horizon_label="12_MONTHS",
            bull_scenario=bull,
            base_scenario=base,
            bear_scenario=bear,
            weighted_expected_return=weighted_er,
            probability_calibration_status="UNCALIBRATED_HEURISTIC_TABLE",
        )

    def evaluate_standalone_attractiveness(
        self,
        alpha_assessment: AlphaAssessment,
        risk_adjusted_metrics: RiskAdjustedMetrics,
        risk_profile: RiskProfileBreakdown,
    ) -> str:
        """
        Determines standalone risk-return profile attractiveness.
        Outputs ATTRACTIVE, NEUTRAL, or UNATTRACTIVE.
        (Strictly does NOT output BUY/SELL/HOLD).
        """
        alpha = alpha_assessment.expected_alpha_capm_12m
        sortino = risk_adjusted_metrics.sortino_ratio
        risk_score = risk_profile.overall_risk_score

        if alpha >= 2.0 and sortino >= 0.80 and risk_score < 70.0:
            return "ATTRACTIVE"
        elif alpha <= -2.0 or sortino < 0.20 or risk_score >= 85.0:
            return "UNATTRACTIVE"
        else:
            return "NEUTRAL"

    def find_superior_opportunities(
        self,
        current_symbol: str,
        current_sector: str,
        current_er: float,
        current_beta: float,
        current_vol: float,
        current_sortino: float,
        peer_records: List[Dict[str, Any]],
    ) -> List[OpportunityAlternative]:
        """
        Scans peer securities to identify alternatives offering:
        1. Higher Expected Return for the Same or Lower Risk (Mean-Variance / Sortino dominance)
        2. Comparable Return for Substantially Lower Risk
        """
        alternatives: List[OpportunityAlternative] = []

        for peer in peer_records:
            p_sym = peer.get("symbol", "").upper()
            if p_sym == current_symbol.upper():
                continue

            p_er = float(peer.get("expected_return_12m", 0.0))
            p_beta = float(peer.get("beta", 1.0))
            p_vol = float(peer.get("volatility", 20.0))
            p_sortino = float(peer.get("sortino_ratio", 0.5))

            # Case A: Same Risk (Beta within ±0.20, Vol within ±4%), Higher Return (at least +2.5% higher)
            if abs(p_beta - current_beta) <= 0.20 and p_vol <= (current_vol + 3.0) and p_er >= (current_er + 2.5):
                alternatives.append(OpportunityAlternative(
                    symbol=p_sym,
                    company_name=peer.get("company_name", p_sym),
                    sector_name=peer.get("sector_name", current_sector),
                    comparison_type="HIGHER_RETURN_SAME_RISK",
                    peer_expected_return_12m=round(p_er, 2),
                    peer_beta=round(p_beta, 2),
                    peer_volatility=round(p_vol, 2),
                    peer_sortino=round(p_sortino, 2),
                    comparative_advantage_narrative=(
                        f"{p_sym} has a higher comparable-basis 12M return estimate ({p_er:.1f}% vs {current_er:.1f}%; Rf + ROE spread, heuristic) "
                        f"with comparable systematic risk (Beta {p_beta:.2f} vs {current_beta:.2f}) "
                        f"and enhanced downside efficiency (Sortino {p_sortino:.2f} vs {current_sortino:.2f})."
                    ),
                ))

            # Case B: Lower Risk (Beta at least 0.25 lower or Vol at least 5% lower), Comparable Return (within ±1.0%)
            elif (p_beta <= current_beta - 0.25 or p_vol <= current_vol - 5.0) and p_er >= (current_er - 1.0):
                alternatives.append(OpportunityAlternative(
                    symbol=p_sym,
                    company_name=peer.get("company_name", p_sym),
                    sector_name=peer.get("sector_name", current_sector),
                    comparison_type="LOWER_RISK_SAME_RETURN",
                    peer_expected_return_12m=round(p_er, 2),
                    peer_beta=round(p_beta, 2),
                    peer_volatility=round(p_vol, 2),
                    peer_sortino=round(p_sortino, 2),
                    comparative_advantage_narrative=(
                        f"{p_sym} has a similar comparable-basis return estimate ({p_er:.1f}% vs {current_er:.1f}%) "
                        f"with materially lower volatility ({p_vol:.1f}% vs {current_vol:.1f}%) "
                        f"and reduced systematic exposure (Beta {p_beta:.2f} vs {current_beta:.2f})."
                    ),
                ))

            if len(alternatives) >= 3:
                break

        return alternatives
