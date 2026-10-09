"""
Portfolio Rebalancing - Risk Monitoring Engine

Detects meaningful metric shifts across portfolio holdings:
1. Volatility expansion (short-term vs. long-term baseline).
2. Asymmetric downside sensitivity (Downside Beta vs. regular Beta).
3. Risk concentration crowding (disproportionate Percentage Contribution to Risk).
4. Ex-ante alpha deterioration & negative hurdle spreads.
5. Cross-agent deterioration (Fundamental solvency drops, Technical breakdowns, Adverse news).
"""

import logging
from typing import Dict, Any, List, Optional
import numpy as np

from backend.agents.portfolio.rebalance_schema import (
    HoldingRiskShift,
    RiskShiftSeverity,
)

logger = logging.getLogger(__name__)


class RiskMonitoringEngine:
    """Deterministic detector of structural risk shifts across portfolio holdings."""

    def __init__(
        self,
        vol_jump_abs_threshold: float = 6.0,      # e.g. +6% volatility expansion
        downside_beta_threshold: float = 1.35,     # Downside beta > 1.35x regular beta
        pcr_crowding_multiplier: float = 1.5,     # Holding PCR > 1.5x its weight
        alpha_deterioration_threshold: float = -2.0 # Negative CAPM alpha < -2%
    ):
        self.vol_jump_abs_threshold = vol_jump_abs_threshold
        self.downside_beta_threshold = downside_beta_threshold
        self.pcr_crowding_multiplier = pcr_crowding_multiplier
        self.alpha_deterioration_threshold = alpha_deterioration_threshold

    def detect_holding_risk_shift(
        self,
        symbol: str,
        company_name: str,
        current_weight: float,
        rr_report: Any,                 # RiskRewardReport
        current_pcr: float,             # Percentage Contribution to Risk (%)
        baseline_pcr: Optional[float] = None,
    ) -> HoldingRiskShift:
        """
        Analyzes a single security's latest assessment against historical baselines
        to determine if risk is expanding structurally or merely fluctuating within noise.
        """
        # 1. Volatilities: 20D/60D short-term vs. 252D long-term baseline
        hr = getattr(rr_report, "historical_risk", None)
        base_vol = float(hr.volatility_252d) if hr else 20.0
        short_vol = float(hr.volatility_20d) if hr and hr.volatility_20d > 0 else base_vol
        vol_delta = round(short_vol - base_vol, 2)
        vol_pct_change = round(((short_vol - base_vol) / base_vol) * 100.0, 2) if base_vol > 0 else 0.0

        # 2. Downside Beta: Downside sensitivity vs. standard systematic Beta
        reg_beta = float(hr.beta_nifty50) if hr else 1.0
        down_beta = float(hr.downside_beta) if hr else reg_beta
        down_beta_delta = round(down_beta - reg_beta, 2)
        down_beta_pct_change = round(((down_beta - reg_beta) / reg_beta) * 100.0, 2) if reg_beta > 0 else 0.0

        # 3. Risk Contribution (PCR) Crowding
        base_pcr = baseline_pcr if baseline_pcr is not None else (current_weight * 100.0)
        pcr_delta = round(current_pcr - base_pcr, 2)

        # 4. Expected 12M Alpha vs. CAPM Hurdle
        alpha_rep = getattr(rr_report, "alpha_assessment", None)
        exp_alpha = float(alpha_rep.expected_alpha_capm_12m) if alpha_rep else 0.0

        # 5. Cross-agent Evidence Trends
        rp = getattr(rr_report, "risk_profile", None)
        fund_score = float(rp.fundamental_risk_score) if rp else 50.0
        tech_score = float(rp.technical_risk_score) if rp else 50.0
        event_score = float(rp.event_risk_score) if rp else 35.0

        fund_trend = "DETERIORATING" if fund_score > 65.0 else "IMPROVING" if fund_score < 35.0 else "STABLE"
        tech_trend = "BREAKDOWN" if tech_score > 65.0 else "BULLISH" if tech_score < 35.0 else "CONSOLIDATION"

        # 6. Evaluate Severity Tier & Explainable Threshold Tracking
        severity_signals = 0
        narrative_parts = []
        thresholds_crossed: List[str] = []

        # Signal A: Rapid Volatility Expansion
        if vol_delta >= self.vol_jump_abs_threshold:
            severity_signals += 1
            narrative_parts.append(f"Short-term volatility spiked by +{vol_delta}% over baseline")
            thresholds_crossed.append(f"Volatility delta (+{vol_delta:.1f}%) >= jump threshold (+{self.vol_jump_abs_threshold:.1f}%)")

        # Signal B: Severe Asymmetric Downside Beta
        if down_beta >= (reg_beta * self.downside_beta_threshold) and down_beta >= 1.4:
            severity_signals += 2
            narrative_parts.append(f"Downside Beta ({down_beta:.2f}) expanded significantly vs systematic Beta ({reg_beta:.2f})")
            thresholds_crossed.append(f"Downside Beta ({down_beta:.2f}) >= {self.downside_beta_threshold:.2f}x regular beta ({reg_beta:.2f})")
        elif down_beta_delta >= 0.35:
            severity_signals += 1
            narrative_parts.append(f"Downside Beta elevated (+{down_beta_delta:.2f})")
            thresholds_crossed.append(f"Downside Beta delta (+{down_beta_delta:.2f}) >= expansion threshold (+0.35)")

        # Signal C: Risk Contribution Dominance / Crowding
        weight_pct = current_weight * 100.0
        pcr_threshold = max(weight_pct * self.pcr_crowding_multiplier, 35.0)
        if current_pcr >= pcr_threshold:
            severity_signals += 1
            narrative_parts.append(f"Holding dominates {current_pcr:.1f}% of total portfolio risk (weight: {weight_pct:.1f}%)")
            thresholds_crossed.append(f"PCR ({current_pcr:.1f}%) >= crowding threshold ({pcr_threshold:.1f}%)")

        # Signal D: Negative Expected Alpha with Fundamental Deterioration
        if exp_alpha < self.alpha_deterioration_threshold:
            severity_signals += 1
            narrative_parts.append(f"Ex-ante CAPM alpha decayed to {exp_alpha:.2f}%")
            thresholds_crossed.append(f"Expected alpha ({exp_alpha:.2f}%) < deterioration hurdle ({self.alpha_deterioration_threshold:.2f}%)")

        if fund_trend == "DETERIORATING":
            severity_signals += 1
            narrative_parts.append("Balance sheet solvency / fundamental risk elevated")
            thresholds_crossed.append(f"Fundamental risk score ({fund_score:.1f}) > 65.0 (solvency/health deterioration)")

        if tech_trend == "BREAKDOWN":
            severity_signals += 1
            narrative_parts.append("Technical trend breakdown detected")
            thresholds_crossed.append(f"Technical risk score ({tech_score:.1f}) > 65.0 (momentum trend breakdown)")

        if event_score >= 60.0:
            severity_signals += 1
            narrative_parts.append("Material adverse news catalyst risk")
            thresholds_crossed.append(f"Event risk score ({event_score:.1f}) >= 60.0 (material adverse news risk)")

        # Determine Tier and Applied Severity Rule
        if severity_signals >= 4 or (exp_alpha < -4.0 and down_beta > 1.8):
            tier = RiskShiftSeverity.CRITICAL
            severity_rule = f"CRITICAL: >= 4 risk anomaly signals (triggered {severity_signals}) or extreme tail breakdown"
        elif severity_signals >= 2:
            tier = RiskShiftSeverity.ELEVATED
            severity_rule = f"ELEVATED: >= 2 risk anomaly signals (triggered {severity_signals})"
        elif severity_signals == 1:
            tier = RiskShiftSeverity.MODERATE
            severity_rule = f"MODERATE: 1 risk anomaly signal (triggered {severity_signals})"
        else:
            tier = RiskShiftSeverity.BENIGN
            severity_rule = "BENIGN: Monitored risk metrics remain within normal variance"

        if not narrative_parts:
            narrative = "Risk parameters remain within normal historical variance."
        else:
            narrative = "; ".join(narrative_parts) + "."

        return HoldingRiskShift(
            symbol=symbol,
            company_name=company_name,
            current_weight=round(current_weight, 4),
            baseline_volatility=round(base_vol, 2),
            latest_volatility=round(short_vol, 2),
            volatility_delta=vol_delta,
            volatility_pct_change=vol_pct_change,
            baseline_downside_beta=round(reg_beta, 2),
            latest_downside_beta=round(down_beta, 2),
            downside_beta_delta=down_beta_delta,
            downside_beta_pct_change=down_beta_pct_change,
            baseline_pcr=round(base_pcr, 2),
            latest_pcr=round(current_pcr, 2),
            pcr_delta=pcr_delta,
            expected_alpha_12m=round(exp_alpha, 2),
            fundamental_health_trend=fund_trend,
            technical_momentum_trend=tech_trend,
            shift_severity=tier,
            shift_narrative=narrative,
            thresholds_crossed=thresholds_crossed,
            severity_rule_applied=severity_rule,
        )
