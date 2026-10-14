"""
News Intelligence & Catalyst Agent Orchestrator

Core Responsibility:
Analyze financial news and determine whether it is good or bad for the affected
company/sector/market, how strongly it affects them, why, and with what confidence.

Strictly excludes:
- Market Regime determination (owned by Market Sentiment Agent)
- Systemic Risk / Portfolio Risk (owned by Risk Agent)
- Buy/Sell/Hold trading recommendations (owned by Reasoning Agent)
- Technical indicators / technical_features
"""

import logging

import pandas as pd
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.agents.news.catalyst_engine import CatalystEngine
from backend.agents.news.entity_resolver import EntityResolver
from backend.agents.news.event_study import EventStudyEngine
from backend.agents.news.schema import (
    CompanyNewsState,
    MacroNewsImpactState,
    NewsEvent,
    NewsIntelligenceReport,
)
from backend.database.connection import get_connection
from backend.providers.marketaux.client import MarketauxClient
from backend.agents.common.evidence_store import AgentEvidenceStore

logger = logging.getLogger(__name__)

DIRECTION_SIGN_MAP = {
    "VERY_POSITIVE": 1.0,
    "POSITIVE": 0.7,
    "NEUTRAL": 0.0,
    "NEGATIVE": -0.7,
    "VERY_NEGATIVE": -1.0,
    "MIXED": 0.0,
    "UNCERTAIN": 0.0,
}


def _score_to_direction(score: float) -> str:
    """Convert weighted financial impact score (-100 to +100) into impact direction."""
    if score >= 45:
        return "VERY_POSITIVE"
    elif score >= 15:
        return "POSITIVE"
    elif score <= -45:
        return "VERY_NEGATIVE"
    elif score <= -15:
        return "NEGATIVE"
    else:
        return "NEUTRAL"


class NewsIntelligenceAgent:
    """
    Financial News Intelligence & Catalyst Agent.
    Evaluates news catalysts and quantifies their economic financial impact
    across individual equities, industry sectors, and broad macro streams.
    """

    def __init__(
        self,
        client: Optional[MarketauxClient] = None,
        entity_resolver: Optional[EntityResolver] = None,
        catalyst_engine: Optional[CatalystEngine] = None,
        event_study_engine: Optional[EventStudyEngine] = None,
    ):
        self.client = client or MarketauxClient()
        self.resolver = entity_resolver or EntityResolver()
        self.catalyst_engine = catalyst_engine or CatalystEngine()
        self.event_study_engine = event_study_engine or EventStudyEngine()
        self.evidence_store = AgentEvidenceStore()

    def check_stock_move_trigger(
        self,
        symbol: str,
        threshold_1d: float = 0.025,  # 2.5% move
        threshold_3d: float = 0.050,  # 5.0% move
    ) -> Tuple[bool, str, Optional[float], Optional[float]]:
        """
        Check price_history to determine if an individual stock has had an anomalous move
        justifying an API news query, preserving daily API quota for market-wide catalysts.
        """
        resolved = self.resolver.resolve_symbol(symbol)
        if not resolved or not resolved.get("company_id"):
            return True, "Unmapped equity; query allowed by default", None, None

        comp_id = resolved["company_id"]

        try:
            conn = get_connection()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT candle_datetime, close_price
                    FROM price_history_clean
                    WHERE company_id = %s AND timeframe = '1D'
                    ORDER BY candle_datetime DESC
                    LIMIT 5;
                    """,
                    (comp_id,),
                )
                rows = cur.fetchall()
            conn.close()

            if len(rows) >= 2:
                p_latest = float(rows[0][1])
                p_prev1 = float(rows[1][1])
                ret_1d = (p_latest - p_prev1) / p_prev1 if p_prev1 > 0 else 0.0

                ret_3d = None
                if len(rows) >= 4:
                    p_prev3 = float(rows[3][1])
                    ret_3d = (p_latest - p_prev3) / p_prev3 if p_prev3 > 0 else None

                if abs(ret_1d) >= threshold_1d:
                    reason = f"Anomalous 1-day price move ({ret_1d:+.2%}) exceeds ±{threshold_1d:.1%} threshold"
                    return True, reason, ret_1d, ret_3d
                if ret_3d is not None and abs(ret_3d) >= threshold_3d:
                    reason = f"Anomalous 3-day cumulative move ({ret_3d:+.2%}) exceeds ±{threshold_3d:.1%} threshold"
                    return True, reason, ret_1d, ret_3d

                reason = f"Normal price volatility (1D: {ret_1d:+.2%}, 3D: {ret_3d:+.2% if ret_3d else 'N/A'}); within ±{threshold_1d:.1%} band"
                return False, reason, ret_1d, ret_3d

        except Exception as e:
            logger.error(f"Error checking move trigger for {symbol}: {e}")

        return True, "No recent price history found; allowed by default", None, None

    def get_company_news_state(
        self,
        symbol: str,
        force_refresh: bool = False,
        force_fetch: bool = False,
        as_of_date: Optional[date] = None,
    ) -> CompanyNewsState:
        """
        Analyze financial news and determine whether it is good or bad for the target company,
        how strongly it affects it, why, and with what confidence.
        """
        resolved = self.resolver.resolve_symbol(symbol)
        comp_name = resolved.get("company_name", symbol) if resolved else symbol
        comp_id = resolved.get("company_id") if resolved else None

        pit_mode = as_of_date is not None and as_of_date < date.today()

        # Check move trigger (live mode only; point-in-time reads stored articles)
        if pit_mode:
            is_triggered, trigger_reason, ret_1d, ret_3d = True, f"Point-in-time read as of {as_of_date}", None, None
        else:
            is_triggered, trigger_reason, ret_1d, ret_3d = self.check_stock_move_trigger(symbol)

        if not is_triggered and not force_fetch:
            summary = (
                f"{comp_name} ({symbol}) is trading within standard volatility limits ({trigger_reason}). "
                "News query suppressed to conserve API budget for macro catalysts."
            )
            return CompanyNewsState(
                symbol=symbol.upper(),
                company_id=comp_id,
                company_name=comp_name,
                article_count=0,
                average_article_sentiment=0.0,
                net_financial_impact_score=0.0,
                dominant_direction="NEUTRAL",
                confidence=0.0,
                catalyst_events=[],
                top_headlines=[],
                impact_reasons=[],
                catalyst_summary=summary,
                fetch_suppressed=True,
                trigger_reason=trigger_reason,
                recent_price_move_1d=ret_1d,
                recent_price_move_3d=ret_3d,
            )

        # Fetch articles (PostgreSQL cache first, then API). Point-in-time runs
        # only see stored articles published on or before as_of_date.
        if pit_mode:
            raw_articles = self.client.get_company_news_as_of(symbol, as_of_date)
        else:
            raw_articles = self.client.get_company_news(symbol, force_refresh=force_refresh)

        events: List[NewsEvent] = []
        sentiments: List[float] = []
        headlines: List[str] = []
        impact_reasons: List[str] = []

        weighted_impact_sum = 0.0
        total_importance = 0.0
        confidences: List[float] = []

        for art in raw_articles:
            event = self.catalyst_engine.classify_article(art, resolved_company=resolved)
            event_id = self.catalyst_engine.persist_event(event)
            if event_id:
                event.event_id = event_id
                # Realised post-event returns are future data for a historical run
                if not pit_mode:
                    self.event_study_engine.evaluate_event_returns(event)

            events.append(event)
            sentiments.append(event.article_sentiment_score)
            if event.headline:
                headlines.append(event.headline)

            # Importance-weighted financial impact calculation
            imp = event.primary_impact
            sign = DIRECTION_SIGN_MAP.get(imp.direction, 0.0)
            weight = max(1, event.importance_score)

            weighted_impact_sum += (sign * imp.magnitude * weight)
            total_importance += weight
            confidences.append(imp.confidence)
            impact_reasons.append(f"[{imp.direction} | Magnitude {imp.magnitude}/100]: {imp.reason}")

        avg_sentiment = (sum(sentiments) / len(sentiments)) if sentiments else 0.0
        net_impact_score = (weighted_impact_sum / total_importance) if total_importance > 0 else 0.0
        dominant_direction = _score_to_direction(net_impact_score)
        avg_confidence = (sum(confidences) / len(confidences)) if confidences else 0.0

        # Build clean financial impact summary
        if events:
            top_catalyst = max(events, key=lambda e: e.importance_score)
            summary = (
                f"{comp_name} ({symbol}): Overall financial news impact is {dominant_direction} "
                f"({net_impact_score:+.1f}/100, confidence: {avg_confidence:.2f}). "
                f"Article linguistic tone: {avg_sentiment:+.2f}. "
                f"Key Catalyst: '{top_catalyst.headline}' ({top_catalyst.primary_impact.direction}, "
                f"magnitude {top_catalyst.primary_impact.magnitude}/100). "
                f"Economic Reason: {top_catalyst.primary_impact.reason}"
            )
        else:
            summary = f"No recent high-impact catalysts identified for {comp_name} ({symbol})."

        state = CompanyNewsState(
            symbol=symbol.upper(),
            company_id=comp_id,
            company_name=comp_name,
            article_count=len(events),
            average_article_sentiment=avg_sentiment,
            net_financial_impact_score=net_impact_score,
            dominant_direction=dominant_direction,
            confidence=avg_confidence,
            catalyst_events=events,
            top_headlines=headlines[:5],
            impact_reasons=impact_reasons[:5],
            catalyst_summary=summary,
            fetch_suppressed=False,
            trigger_reason=trigger_reason,
            recent_price_move_1d=ret_1d,
            recent_price_move_3d=ret_3d,
        )

        try:
            self.evidence_store.save_analysis(
                entity_id=symbol.upper(),
                agent_type="NEWS",
                structured_output=state.to_dict(),
                data_as_of=as_of_date or date.today(),
                company_id=comp_id,
                entity_type="COMPANY",
                agent_version="1.0",
                confidence_score=avg_confidence,
                input_lineage={
                    "article_count": len(events),
                    "net_impact_score": net_impact_score,
                    "dominant_direction": dominant_direction,
                },
                pit_as_of=as_of_date,
            )
        except Exception as ex:
            logger.warning("Failed to persist news analysis to evidence store: %s", ex)

        return state

    def get_company_hub_state(
        self,
        symbol: str,
        as_of_date: Optional[date] = None,
        refresh: bool = True,
        window_days: int = 30,
    ) -> CompanyNewsState:
        """
        Multi-source company news state from the unified news store: sentiment
        over every stored story (Google News, ET, Moneycontrol, NSE filings,
        GDELT, Marketaux), the company's past price reactions to news (event
        study), and how the stock moves relative to its index and sector.
        Live runs refresh company sources first; historical runs only read.
        """
        from backend.agents.common.sector_index_map import map_sector_to_index
        from backend.agents.news.event_study_runner import index_closes, run_for_company, stock_closes, study_report
        from backend.agents.news.news_hub import NewsHub
        from backend.analytics.market_model import relative_behaviour

        as_of = as_of_date or date.today()
        pit_mode = as_of < date.today()
        conn = get_connection()
        try:
            hub = NewsHub(conn)
            ref = hub.company(symbol)
            if ref is None:
                raise ValueError(f"Unknown symbol {symbol}")
            refresh_status = {}
            if refresh and not pit_mode:
                refresh_status = hub.refresh_company(ref.symbol, days=window_days)
            sent = hub.company_sentiment(ref.company_id, as_of=as_of, days=window_days)

            run_for_company(conn, ref.company_id)
            study = study_report(conn, as_of=as_of if pit_mode else None, company_id=ref.company_id)

            cur = conn.cursor()
            cur.execute(
                "SELECT s.sector_name FROM companies c LEFT JOIN sectors s ON s.sector_id = c.sector_id WHERE c.company_id = %s",
                (ref.company_id,),
            )
            sector_name = (cur.fetchone() or [None])[0]
            stock = stock_closes(cur, ref.company_id)
            stock = stock[stock.index <= pd.Timestamp(as_of)]
            rel = {}
            for label, sym in (("NIFTY 50", "NIF50"), ("sector", map_sector_to_index(sector_name))):
                if not sym:
                    continue
                idx = index_closes(cur, sym)
                idx = idx[idx.index <= pd.Timestamp(as_of)]
                if not idx.empty and not stock.empty:
                    rel[label if label != "sector" else f"sector ({sym})"] = relative_behaviour(stock, idx, label=sym)
            cur.close()
        finally:
            conn.close()

        score = float(sent["score"])
        stories = int(sent["stories"])
        top = sent["top_stories"]
        summary = (
            f"{ref.name} ({ref.symbol}): {sent['label']} news tone ({score:+.2f}) across {stories} stories "
            f"from {', '.join(sorted(sent['by_source'])) or 'no sources'} in the {window_days} days to {as_of}."
        )
        state = CompanyNewsState(
            symbol=ref.symbol,
            company_id=ref.company_id,
            company_name=ref.name,
            article_count=int(sent["items"]),
            average_article_sentiment=score,
            net_financial_impact_score=score * 100.0,
            dominant_direction=_score_to_direction(score * 100.0),
            # More independent stories -> more confidence in the average tone
            confidence=round(min(0.9, stories / (stories + 10.0)), 3),
            top_headlines=[t["title"] for t in top[:5]],
            impact_reasons=[f"[{t['sentiment']:+.2f} | {t['event_type']}] {t['title']} ({', '.join(t['sources'])})" for t in top[:5]],
            catalyst_summary=summary,
            trigger_reason="multi-source news hub" + (" (point-in-time read)" if pit_mode else ""),
            multi_source_sentiment=sent,
            event_study=study,
            relative_behaviour=rel,
            refresh_status=refresh_status,
            methodology=sent["method"],
        )
        try:
            self.evidence_store.save_analysis(
                entity_id=ref.symbol,
                agent_type="NEWS",
                structured_output=state.to_dict(),
                data_as_of=as_of,
                company_id=ref.company_id,
                entity_type="COMPANY",
                agent_version="2.0-hub",
                confidence_score=state.confidence,
                input_lineage={"stories": stories, "items": sent["items"], "by_source": sent["by_source"],
                               "news_ids": [t["news_id"] for t in top]},
                pit_as_of=as_of_date,
            )
        except Exception as ex:
            logger.warning("Failed to persist hub news analysis: %s", ex)
        return state

    def get_market_news_state(self, force_refresh: bool = False) -> MacroNewsImpactState:
        """
        Analyze macro and broad market news and quantify financial impacts across
        different sectors without predicting overall market regime or systemic risk.
        """
        market_articles = self.client.get_market_news(force_refresh=force_refresh)
        crude_articles = self.client.get_topic_news("Crude Oil", query_type="macro", force_refresh=force_refresh)
        rbi_articles = self.client.get_topic_news("RBI repo rate", query_type="macro", force_refresh=force_refresh)
        fx_articles = self.client.get_topic_news("rupee USD INR", query_type="macro", force_refresh=force_refresh)

        macro_events: List[NewsEvent] = []
        all_articles = [("market", a) for a in market_articles] + \
                       [("crude", a) for a in crude_articles] + \
                       [("rbi", a) for a in rbi_articles] + \
                       [("fx", a) for a in fx_articles]

        for _, art in all_articles:
            ev = self.catalyst_engine.classify_article(art, resolved_company=None)
            self.catalyst_engine.persist_event(ev)
            macro_events.append(ev)

        # Count positive vs negative catalysts
        pos_count = 0
        neg_count = 0
        neutral_count = 0
        hi_pos_count = 0
        hi_neg_count = 0

        weighted_market_impact = 0.0
        total_market_importance = 0.0
        confidences: List[float] = []

        dominant_positive: List[str] = []
        dominant_negative: List[str] = []

        # Multi-entity sector impact aggregator
        sector_impact_map: Dict[str, Dict[str, Any]] = {}

        for ev in macro_events:
            p_imp = ev.primary_impact
            direction = p_imp.direction
            magnitude = p_imp.magnitude
            importance = ev.importance_score
            is_high_impact = importance >= 75

            if "POSITIVE" in direction:
                pos_count += 1
                if is_high_impact:
                    hi_pos_count += 1
                    dominant_positive.append(f"{ev.headline} (+{magnitude})")
            elif "NEGATIVE" in direction:
                neg_count += 1
                if is_high_impact:
                    hi_neg_count += 1
                    dominant_negative.append(f"{ev.headline} (-{magnitude})")
            else:
                neutral_count += 1

            sign = DIRECTION_SIGN_MAP.get(direction, 0.0)
            weight = max(1, importance)
            weighted_market_impact += (sign * magnitude * weight)
            total_market_importance += weight
            confidences.append(p_imp.confidence)

            # Aggregate asymmetric sector impacts
            for ent in ev.entity_impacts:
                sec_name = ent.entity_name
                if sec_name not in sector_impact_map or ent.magnitude > sector_impact_map[sec_name].get("magnitude", 0):
                    sector_impact_map[sec_name] = {
                        "direction": ent.direction,
                        "magnitude": ent.magnitude,
                        "confidence": ent.confidence,
                        "time_horizon": ent.time_horizon,
                        "reason": ent.reason,
                    }

        net_news_impact = (weighted_market_impact / total_market_importance) if total_market_importance > 0 else 0.0
        overall_direction = _score_to_direction(net_news_impact)
        avg_confidence = (sum(confidences) / len(confidences)) if confidences else 0.0

        # Construct clear News Impact Summary
        narrative = (
            f"News Impact Summary: Tracked {len(macro_events)} macro catalysts. "
            f"Positive Catalysts: {pos_count} (High-Impact: {hi_pos_count}), "
            f"Negative Catalysts: {neg_count} (High-Impact: {hi_neg_count}), "
            f"Neutral: {neutral_count}. Net News Impact: {net_news_impact:+.1f}/100 ({overall_direction})."
        )

        return MacroNewsImpactState(
            positive_catalysts_count=pos_count,
            negative_catalysts_count=neg_count,
            neutral_catalysts_count=neutral_count,
            high_impact_positive_count=hi_pos_count,
            high_impact_negative_count=hi_neg_count,
            net_news_impact=net_news_impact,
            dominant_direction=overall_direction,
            confidence=avg_confidence,
            dominant_positive_catalysts=dominant_positive[:3],
            dominant_negative_catalysts=dominant_negative[:3],
            sector_impact_map=sector_impact_map,
            active_macro_catalysts=macro_events,
            impact_summary_narrative=narrative,
        )

    def run_analysis(
        self,
        symbols: Optional[List[str]] = None,
        force_refresh: bool = False,
    ) -> NewsIntelligenceReport:
        """
        Execute comprehensive financial news impact analysis.
        Calculates direction, magnitude, confidence, and asymmetric impacts
        for macro streams and anomalous equity movers.
        """
        # 1. Macro News Impact
        macro_state = self.get_market_news_state(force_refresh=force_refresh)
        all_events: List[NewsEvent] = list(macro_state.active_macro_catalysts)

        # 2. Company Evaluations
        candidate_symbols = symbols or ["RELIANCE", "TCS"]
        company_states: Dict[str, CompanyNewsState] = {}

        for sym in candidate_symbols:
            c_state = self.get_company_news_state(sym, force_refresh=force_refresh, force_fetch=True if symbols else False)
            company_states[sym] = c_state
            if not c_state.fetch_suppressed:
                all_events.extend(c_state.catalyst_events)

        # 3. Quota Status
        quota = self.client.get_quota_status()

        # 4. Objective Strategic Executive Summary
        exec_summary = (
            f"Financial News Impact Report as of {date.today()}: "
            f"Net News Impact: {macro_state.net_news_impact:+.1f}/100 ({macro_state.dominant_direction}, confidence {macro_state.confidence:.2f}). "
            f"Positive Catalysts: {macro_state.positive_catalysts_count} (High-Impact: {macro_state.high_impact_positive_count}) vs "
            f"Negative Catalysts: {macro_state.negative_catalysts_count} (High-Impact: {macro_state.high_impact_negative_count}). "
            f"Active Sector Impacts: {len(macro_state.sector_impact_map)} sectors tracked with asymmetric exposure. "
            f"API Budget: {quota['remaining_calls']}/{quota['max_daily_calls']} calls remaining."
        )

        return NewsIntelligenceReport(
            as_of_date=date.today(),
            market_news_state=macro_state,
            company_states=company_states,
            all_recent_events=all_events,
            quota_status=quota,
            executive_summary=exec_summary,
        )
