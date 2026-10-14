"""
Fundamental Pillars Scorecard Engine

Synthesizes complex multi-dimensional financial features into 5 standardized 0-100 pillar scores:
1. Growth Quality Score (0-100)
2. Profitability & Moat Score (0-100)
3. Solvency & Balance Sheet Strength Score (0-100)
4. Cash Flow & Earnings Quality Score (0-100)
5. Valuation Attractiveness Score (0-100)
-> Overall Fundamental Health Grade (A+, A, B+, B, C, D)
"""

from typing import Dict, Any, Optional
import pandas as pd
import numpy as np

from backend.agents.fundamental.schema import FundamentalPillarsScorecard


class FundamentalScorecardEngine:
    """
    Computes standardized 0-100 fundamental health scores and institutional letter grades.
    """

    @classmethod
    def compute_scorecard(
        cls,
        df_feat_annual: pd.DataFrame,
        piotroski_score: int = 5,
        sloan_ratio: Optional[float] = None,
        is_financial: bool = False,
    ) -> FundamentalPillarsScorecard:
        """
        Compute pillar scores from latest annual features and forensic indicators.
        """
        if df_feat_annual.empty:
            return cls._empty_scorecard()

        latest = df_feat_annual.iloc[-1]

        # Extract features
        rev_yoy = cls._float(latest.get("revenue_yoy_growth")) or 0.0
        ebitda_yoy = cls._float(latest.get("ebitda_yoy_growth")) or 0.0
        pat_yoy = cls._float(latest.get("pat_yoy_growth")) or 0.0
        eps_yoy = cls._float(latest.get("eps_yoy_growth")) or 0.0

        roe = cls._float(latest.get("roe")) or 0.0
        roce = cls._float(latest.get("roce")) or 0.0
        roic = cls._float(latest.get("roic")) or 0.0
        roa = cls._float(latest.get("roa")) or 0.0
        ebitda_m = cls._float(latest.get("ebitda_margin")) or 0.0
        pat_m = cls._float(latest.get("pat_margin")) or 0.0

        # Solvency and cash inputs stay None when missing. A missing value scores
        # neutral (no points either way) instead of defaulting to a favourable value.
        de = cls._float(latest.get("debt_to_equity"))
        da = cls._float(latest.get("debt_to_assets"))
        ic = cls._float(latest.get("interest_coverage"))
        cr = cls._float(latest.get("current_ratio"))
        qr = cls._float(latest.get("quick_ratio"))

        cfo_pat = cls._float(latest.get("cfo_to_pat"))
        fcf_m = cls._float(latest.get("fcf_margin"))

        missing_inputs = [
            name for name, val in (
                ("debt_to_equity", de), ("interest_coverage", ic), ("current_ratio", cr),
                ("quick_ratio", qr), ("cfo_to_pat", cfo_pat), ("fcf_margin", fcf_m),
                ("pe_ratio", cls._float(latest.get("pe_ratio"))),
            ) if val is None
        ]

        pe = cls._float(latest.get("pe_ratio"))
        pb = cls._float(latest.get("pb_ratio"))
        ev_ebitda = cls._float(latest.get("ev_to_ebitda"))
        div_yield = cls._float(latest.get("dividend_yield")) or 0.0
        fcf_yield = cls._float(latest.get("fcf_yield")) or 0.0
        peg = cls._float(latest.get("peg_ratio"))

        # ---------------------------------------------------------------------
        # 1. Growth Quality Score (0-100)
        # ---------------------------------------------------------------------
        g_score = 50.0
        # Revenue Growth Contribution
        if rev_yoy >= 0.20:
            g_score += 15.0
        elif rev_yoy >= 0.10:
            g_score += 10.0
        elif rev_yoy < 0.0:
            g_score -= 15.0

        # Profit Growth Contribution
        if pat_yoy >= 0.20:
            g_score += 15.0
        elif pat_yoy >= 0.10:
            g_score += 10.0
        elif pat_yoy < 0.0:
            g_score -= 15.0

        # Operating leverage check (PAT growing faster than Rev)
        if pat_yoy > rev_yoy and pat_yoy > 0:
            g_score += 10.0

        # EPS Growth
        if eps_yoy > 0.15:
            g_score += 10.0

        growth_score = float(np.clip(g_score, 10.0, 98.0))

        # ---------------------------------------------------------------------
        # 2. Profitability & Moat Score (0-100)
        # ---------------------------------------------------------------------
        p_score = 40.0
        if roe >= 0.25:
            p_score += 20.0
        elif roe >= 0.15:
            p_score += 12.0
        elif roe < 0.08:
            p_score -= 12.0

        if roce >= 0.25:
            p_score += 15.0
        elif roce >= 0.15:
            p_score += 8.0

        if roic and roic >= 0.20:
            p_score += 12.0
        elif roic and roic >= 0.12:
            p_score += 6.0

        if pat_m >= 0.18:
            p_score += 13.0
        elif pat_m >= 0.10:
            p_score += 7.0
        elif pat_m < 0.04:
            p_score -= 10.0

        profitability_score = float(np.clip(p_score, 10.0, 99.0))

        # ---------------------------------------------------------------------
        # 3. Solvency & Balance Sheet Strength Score (0-100)
        # ---------------------------------------------------------------------
        if is_financial:
            # Banking Capital Adequacy & Leverage Framework
            s_score = 70.0
            if roa and roa >= 0.015:  # ROA > 1.5% is top tier for banks
                s_score += 15.0
            if de is not None and de <= 6.0:  # Healthy leverage for banks
                s_score += 10.0
        else:
            s_score = 50.0
            if de is not None:
                if de <= 0.05:  # Debt-free
                    s_score += 25.0
                elif de <= 0.40:  # Low debt
                    s_score += 18.0
                elif de > 1.50:
                    s_score -= 20.0

            if ic is not None:
                if ic >= 10.0:
                    s_score += 15.0
                elif ic >= 4.0:
                    s_score += 8.0
                elif ic < 2.0:
                    s_score -= 20.0

            if cr is not None:
                if cr >= 1.5 and (qr is None or qr >= 1.0):
                    s_score += 10.0
                elif cr < 1.0:
                    s_score -= 15.0

        solvency_score = float(np.clip(s_score, 10.0, 99.0))

        # ---------------------------------------------------------------------
        # 4. Cash Flow & Earnings Quality Score (0-100)
        # ---------------------------------------------------------------------
        c_score = 40.0
        # Piotroski F-Score component (up to +25 points)
        c_score += (piotroski_score / 9.0) * 25.0

        # CFO / PAT Cash Conversion
        if cfo_pat is not None:
            if cfo_pat >= 1.0:
                c_score += 15.0
            elif cfo_pat >= 0.75:
                c_score += 8.0
            elif cfo_pat < 0.40:
                c_score -= 15.0

        # FCF Margin
        if fcf_m is not None:
            if fcf_m >= 0.15:
                c_score += 12.0
            elif fcf_m >= 0.05:
                c_score += 6.0
            elif fcf_m < 0.0:
                c_score -= 10.0

        # Sloan Accrual check
        if sloan_ratio is not None:
            if sloan_ratio < -0.02:
                c_score += 8.0
            elif sloan_ratio > 0.08:
                c_score -= 12.0

        cash_score = float(np.clip(c_score, 10.0, 98.0))

        # ---------------------------------------------------------------------
        # 5. Valuation Attractiveness Score (0-100)
        # ---------------------------------------------------------------------
        v_score = 50.0
        if pe is not None and pe > 0:
            if pe <= 15.0:
                v_score += 18.0
            elif pe <= 25.0:
                v_score += 8.0
            elif pe >= 60.0:
                v_score -= 18.0

        if peg is not None and peg > 0:
            if peg <= 1.0:
                v_score += 15.0
            elif peg <= 1.5:
                v_score += 7.0
            elif peg > 2.5:
                v_score -= 12.0

        if div_yield >= 0.03:
            v_score += 10.0
        if fcf_yield >= 0.05:
            v_score += 10.0

        valuation_score = float(np.clip(v_score, 10.0, 95.0))

        # ---------------------------------------------------------------------
        # Overall Score & Letter Grade
        # ---------------------------------------------------------------------
        # Quality pillars dominate; valuation is included at 15% so an expensive
        # stock is not graded as if price did not matter.
        overall_score = (
            (growth_score * 0.17)
            + (profitability_score * 0.26)
            + (solvency_score * 0.21)
            + (cash_score * 0.21)
            + (valuation_score * 0.15)
        )
        overall_score = float(np.clip(overall_score, 10.0, 99.0))

        if overall_score >= 82.0:
            grade = "A+"
            narrative = "Superior Fundamental Quality (High Return on Capital, Low Gearing, Strong Cash Generation)"
        elif overall_score >= 70.0:
            grade = "A"
            narrative = "High Fundamental Quality (Strong Return on Capital, Sound Balance Sheet, Reliable Cash Flow)"
        elif overall_score >= 58.0:
            grade = "B+"
            narrative = "Sound Operating Business (Good Fundamental Strength, Minor Growth or Leverage Trade-offs)"
        elif overall_score >= 46.0:
            grade = "B"
            narrative = "Moderate Quality (Average Margins, Moderate Leverage or Accrual Fluctuations)"
        elif overall_score >= 34.0:
            grade = "C"
            narrative = "Vulnerable Fundamentals (Subdued Return on Capital, Elevated Debt or Weak Cash Conversion)"
        else:
            grade = "D"
            narrative = "Distressed / High Fundamental Risk (Operating Losses, High Debt Burden, or Severe Working Capital Drag)"

        return FundamentalPillarsScorecard(
            growth_score=round(growth_score, 1),
            profitability_score=round(profitability_score, 1),
            solvency_score=round(solvency_score, 1),
            cash_flow_quality_score=round(cash_score, 1),
            valuation_attractiveness_score=round(valuation_score, 1),
            overall_fundamental_score=round(overall_score, 1),
            health_grade=grade,
            grade_narrative=narrative,
            missing_inputs=missing_inputs,
        )

    @classmethod
    def _empty_scorecard(cls) -> FundamentalPillarsScorecard:
        return FundamentalPillarsScorecard(
            growth_score=50.0,
            profitability_score=50.0,
            solvency_score=50.0,
            cash_flow_quality_score=50.0,
            valuation_attractiveness_score=50.0,
            overall_fundamental_score=50.0,
            health_grade="B",
            grade_narrative="Baseline / Neutral Scorecard",
        )

    @staticmethod
    def _float(val: Any) -> Optional[float]:
        if val is None or pd.isna(val):
            return None
        try:
            return float(val)
        except (ValueError, TypeError):
            return None
