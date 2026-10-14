"""
Flattens a completed analysis into citable facts.

Each Fact has a short stable id the explainer cites in square brackets, e.g.
[F3], plus the evidence-store analysis id, table, period and URL behind it,
so every sentence in an explanation can be traced to data.
"""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Fact:
    fid: str
    section: str          # fundamental, technical, news, market, risk_reward
    text: str             # one self-contained sentence with the number in it
    value: Optional[float] = None
    unit: str = ""
    source: str = ""      # table / model / url
    analysis_id: Optional[int] = None
    period: str = ""
    priority: int = 2     # 1 = always include in context

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _fmt(v: Optional[float], unit: str) -> str:
    if v is None:
        return "n/a"
    if unit == "%":
        return f"{v * 100:.1f}%"
    if unit == "pct":
        return f"{v:.2f}%"
    if unit == "x":
        return f"{v:.2f}x"
    if unit == "INR cr":
        return f"INR {v:,.0f} crore"
    if unit == "INR":
        return f"INR {v:,.2f}"
    if unit == "days":
        return f"{v:.0f} days"
    if unit == "count":
        return f"{v:.0f}"
    return f"{v:.3g}"


class FactBuilder:
    def __init__(self):
        self.facts: List[Fact] = []

    def add(self, section: str, text: str, value=None, unit="", source="", analysis_id=None, period="", priority=2) -> str:
        fid = f"F{len(self.facts) + 1}"
        self.facts.append(Fact(fid, section, text, None if value is None else float(value), unit, source, analysis_id, period, priority))
        return fid

    # -- per agent -----------------------------------------------------------

    def risk_reward(self, rr: Dict[str, Any], analysis_id: Optional[int]):
        sym = rr.get("symbol")
        er = rr.get("expected_return") or {}
        for key, label in (("short_term_20d", "20-day"), ("medium_term_60d", "60-day"), ("long_term_12m", "12-month")):
            h = er.get(key) or {}
            if h.get("expected_return_pct") is None:
                continue
            heur = " This is a heuristic estimate, not a validated forecast." if h.get("is_heuristic", True) else ""
            self.add("risk_reward",
                     f"{sym} {label} expected return estimate is {h['expected_return_pct']:.2f}% "
                     f"(range {h.get('uncertainty_range_lower', 0):.1f}% to {h.get('uncertainty_range_upper', 0):.1f}%), "
                     f"anchored on {h.get('primary_anchor')}.{heur}",
                     h["expected_return_pct"], "pct", "risk_reward.expected_return." + key, analysis_id,
                     rr.get("data_as_of", ""), priority=1)
        hr = rr.get("historical_risk") or {}
        if hr:
            self.add("risk_reward", f"Annualised volatility over the last year is {hr.get('volatility_252d', 0):.1f}% and beta to NIFTY 50 is {hr.get('beta_nifty50', 0):.2f}.",
                     hr.get("volatility_252d"), "pct", "risk_reward.historical_risk", analysis_id, rr.get("data_as_of", ""), 1)
            self.add("risk_reward", f"Maximum drawdown in the price history is {hr.get('max_drawdown', 0):.1f}% and the stock is currently {hr.get('current_drawdown', 0):.1f}% below its peak.",
                     hr.get("current_drawdown"), "pct", "risk_reward.historical_risk", analysis_id, rr.get("data_as_of", ""))
            self.add("risk_reward", f"One-day 95% historical Value at Risk is {hr.get('var_95_1d', 0):.2f}% (expected shortfall {hr.get('cvar_95_1d', 0):.2f}%).",
                     hr.get("var_95_1d"), "pct", "risk_reward.historical_risk", analysis_id)
            if hr.get("beta_sector") is not None:
                self.add("risk_reward", f"Beta to its sector index is {hr['beta_sector']:.2f}.", hr["beta_sector"], "x",
                         "risk_reward.historical_risk.beta_sector", analysis_id)
        req = rr.get("required_return") or {}
        if req:
            self.add("risk_reward", f"The CAPM required return is {req.get('capm_hurdle_rate', 0):.2f}% using a {req.get('risk_free_rate', 0):.2f}% RBI 10-year yield and a {req.get('market_equity_risk_premium', 0):.2f}% equity risk premium.",
                     req.get("capm_hurdle_rate"), "pct", "risk_reward.required_return", analysis_id, priority=1)
        al = rr.get("alpha_assessment") or {}
        if al.get("realized_alpha_1y") is not None:
            self.add("risk_reward", f"Realised Jensen's alpha over the past year was {al['realized_alpha_1y']:.2f}%.",
                     al["realized_alpha_1y"], "pct", "risk_reward.alpha_assessment", analysis_id)
        sa = rr.get("signal_alignment") or {}
        if sa:
            self.add("risk_reward", f"Signals: fundamental '{sa.get('fundamental_signal')}', technical '{sa.get('technical_signal')}', news '{sa.get('news_signal')}', market '{sa.get('market_regime_signal')}' (alignment: {sa.get('alignment_level')}).",
                     None, "", "risk_reward.signal_alignment", analysis_id, priority=1)
        att = rr.get("standalone_attractiveness")
        if isinstance(att, str) and att:
            self.add("risk_reward", f"The Risk & Reward agent's heuristic classification of standalone risk-reward is {att}.", None, "",
                     "risk_reward.standalone_attractiveness", analysis_id, priority=1)
        for w in (rr.get("warnings") or [])[:4]:
            self.add("risk_reward", f"Caveat: {w}", None, "", "risk_reward.warnings", analysis_id)

    def fundamental(self, fo: Dict[str, Any], analysis_id: Optional[int]):
        rep = fo.get("research_report") or {}
        for sec_key, sec in (rep.get("sections") or {}).items():
            self.add("fundamental", f"{sec['title']}: {sec['assessment']}.", None, "", f"research_report.{sec_key}", analysis_id,
                     rep.get("as_of_date", ""), priority=1)
            for m in sec.get("metrics", []):
                if m.get("value") is None:
                    continue
                self.add("fundamental", f"{m['label']} is {_fmt(m['value'], m['unit'])} ({m['period']}).",
                         m["value"], m["unit"], m.get("source", ""), analysis_id, m.get("period", ""))
        sc = fo.get("scorecard") or {}
        if sc:
            self.add("fundamental", f"Fundamental scorecard: overall {sc.get('overall_fundamental_score')}/100, grade {sc.get('health_grade')}.",
                     sc.get("overall_fundamental_score"), "", "fundamental.scorecard", analysis_id, priority=1)
        for gap in rep.get("data_gaps", [])[:3]:
            self.add("fundamental", f"Data gap: {gap}", None, "", "research_report.data_gaps", analysis_id)

    def technical(self, to: Dict[str, Any], analysis_id: Optional[int]):
        fc = to.get("price_forecast") or {}
        if fc:
            self.add("technical", f"The technical model ({fc.get('model_version')}) projects a median {fc.get('expected_forward_return_pct', 0):+.2f}% over {fc.get('forecast_horizon_days')} trading days, "
                                  f"with a 10th-90th percentile range of INR {fc.get('lower_bound_terminal_10th', 0):,.2f} to INR {fc.get('upper_bound_terminal_90th', 0):,.2f} from INR {fc.get('current_price', 0):,.2f}.",
                     fc.get("expected_forward_return_pct"), "pct", "technical.price_forecast", analysis_id, priority=1)
            if fc.get("skill_assessment"):
                self.add("technical", fc["skill_assessment"], None, "", "technical.price_forecast.validation", analysis_id, priority=1)
        st = to.get("technical_state") or {}
        if st:
            parts = [f"{k.replace('_', ' ')}: {v}" for k, v in st.items() if isinstance(v, str)][:4]
            if parts:
                self.add("technical", "Technical state - " + "; ".join(parts) + ".", None, "", "technical.technical_state", analysis_id)
        syn = to.get("synthesis") or {}
        if syn.get("headline_condition"):
            self.add("technical", f"Technical headline: {syn['headline_condition']}", None, "", "technical.synthesis", analysis_id)

    def news(self, no: Dict[str, Any], analysis_id: Optional[int]):
        ms = no.get("multi_source_sentiment") or {}
        if ms:
            self.add("news", f"News tone over the last {ms.get('window_days')} days is {ms.get('label')} ({ms.get('score', 0):+.2f} on a -1 to +1 scale) across {ms.get('stories')} distinct stories from {', '.join(sorted(ms.get('by_source', {})))}.",
                     ms.get("score"), "", "news_hub.company_sentiment", analysis_id, ms.get("as_of", ""), priority=1)
            for t in (ms.get("top_stories") or [])[:6]:
                self.add("news", f"Headline ({t['published_at'][:10]}, {', '.join(t['sources'])}, tone {t['sentiment']:+.2f}, type {t['event_type']}): {t['title']}",
                         t["sentiment"], "", t.get("url") or f"news_items #{t['news_id']}", analysis_id, t["published_at"][:10])
        es = (no.get("event_study") or {}).get("company") or {}
        for g in (es.get("by_event_type") or [])[:3]:
            c = g.get("car_0_1") or {}
            if c.get("n"):
                self.add("news", f"Historically, for {g['group']} news this stock's abnormal return over days 0-1 averaged {c.get('mean_pct', 0):+.2f}% (n={c['n']}, t={c.get('t_stat', 'n/a')}).",
                         c.get("mean_pct"), "pct", "news_event_returns", analysis_id)
        sv = ((no.get("event_study") or {}).get("sentiment_validation") or {})
        if sv.get("interpretation"):
            self.add("news", f"Across all stocks, {sv['interpretation'].lower()} (direction agreement {sv.get('direction_agreement')}, n={sv.get('n')}).",
                     sv.get("direction_agreement"), "", "news_event_returns (universe)", analysis_id, priority=1)
        for bench, rb in (no.get("relative_behaviour") or {}).items():
            y = rb.get("1y") or {}
            if y:
                self.add("news", f"Over one year against {rb.get('benchmark', bench)}: beta {y['beta']:.2f}, correlation {y['correlation']:.2f}, annualised alpha {y['alpha_annual_pct']:+.1f}%, idiosyncratic volatility {y['idiosyncratic_vol_pct']:.1f}%.",
                         y["beta"], "x", f"relative_behaviour.{bench}", analysis_id)
            rs = rb.get("relative_strength_pct") or {}
            if rs:
                self.add("news", f"Relative strength vs {rb.get('benchmark', bench)} (log-return difference): " + ", ".join(f"{k} {v:+.1f}%" for k, v in rs.items()) + ".",
                         rs.get("12m"), "pct", f"relative_behaviour.{bench}", analysis_id)

    def market(self, mo: Dict[str, Any], analysis_id: Optional[int]):
        reg = mo.get("market_regime") or {}
        if reg:
            self.add("market", f"Market regime is '{reg.get('regime_name')}' with overall market health {reg.get('overall_market_health')}/100 (trend {reg.get('trend_score')}, breadth {reg.get('breadth_score')}, volatility {reg.get('volatility_score')}).",
                     reg.get("overall_market_health"), "", "market_intelligence.market_regime", analysis_id, mo.get("analysis_date", ""), priority=1)


def build_facts(rr: Dict[str, Any], bundle: Dict[str, Optional[Dict[str, Any]]], rr_analysis_id: Optional[int] = None) -> List[Fact]:
    fb = FactBuilder()
    fb.risk_reward(rr, rr_analysis_id)
    if bundle.get("FUNDAMENTAL"):
        fb.fundamental(bundle["FUNDAMENTAL"]["structured_output"], bundle["FUNDAMENTAL"]["analysis_id"])
    if bundle.get("TECHNICAL"):
        fb.technical(bundle["TECHNICAL"]["structured_output"], bundle["TECHNICAL"]["analysis_id"])
    if bundle.get("NEWS"):
        fb.news(bundle["NEWS"]["structured_output"], bundle["NEWS"]["analysis_id"])
    if bundle.get("MARKET_INTELLIGENCE"):
        fb.market(bundle["MARKET_INTELLIGENCE"]["structured_output"], bundle["MARKET_INTELLIGENCE"]["analysis_id"])
    return fb.facts
