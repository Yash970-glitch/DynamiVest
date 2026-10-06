"""
News Intelligence & Catalyst Agent Orchestrator

Prioritizes Big Macro & Market-Moving Events (Crude Oil, Monetary Policy,
Geopolitics, Systemic Inflation, Currency Stress) over routine single-stock queries.
Applies conditional event-driven filters: only queries stock-specific news
when an equity exhibits anomalous price volatility (|ΔP| >= 2.5%) or is directly
flagged by a major catalyst, protecting the API quota budget.
"""

import logging
import statistics
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.agents.news.catalyst_engine import CatalystEngine
from backend.agents.news.entity_resolver import EntityResolver
from backend.agents.news.event_study import EventStudyEngine
from backend.agents.news.schema import (
    CompanyNewsState,
    MarketNewsState,
    NewsEvent,
    NewsIntelligenceReport,
)
from backend.database.connection import get_connection
from backend.providers.marketaux.client import MarketauxClient

logger = logging.getLogger(__name__)


def _sentiment_to_label(score: float) -> str:
    """Classify numerical sentiment (-1.0 to 1.0) into financial narrative label."""
    if score >= 0.35:
        return "Strongly Bullish"
    elif score >= 0.10:
        return "Mildly Bullish"
    elif score <= -0.35:
        return "Strongly Bearish"
    elif score <= -0.10:
        return "Mildly Bearish"
    else:
        return "Neutral"


class NewsIntelligenceAgent:
    """
    Main News Intelligence Agent orchestrating qualitative catalyst discovery.
    Prioritizes macro events, systemic transmissions, and move-triggered equities.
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

    def check_stock_move_trigger(
        self,
        symbol: str,
        threshold_1d: float = 0.025,  # 2.5% move
        threshold_3d: float = 0.050,  # 5.0% move
    ) -> Tuple[bool, str, Optional[float], Optional[float]]:
        """
        Check price_history to determine if an individual stock has had an anomalous move
        justifying an API news query.
        Returns (is_triggered, trigger_reason, ret_1d, ret_3d).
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
                    FROM price_history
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

                # Trigger checks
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

        # If price data unavailable, allow fetch conservatively
        return True, "No recent price history found; allowed by default", None, None

    def get_company_news_state(
        self,
        symbol: str,
        force_refresh: bool = False,
        force_fetch: bool = False,
    ) -> CompanyNewsState:
        """
        Analyze news flow and extracted catalysts for an individual equity.
        Suppresses query if the stock has not exhibited abnormal price movement,
        conserving API budget for market-wide macro catalysts.
        """
        resolved = self.resolver.resolve_symbol(symbol)
        comp_name = resolved.get("company_name", symbol) if resolved else symbol
        comp_id = resolved.get("company_id") if resolved else None

        # Check move trigger
        is_triggered, trigger_reason, ret_1d, ret_3d = self.check_stock_move_trigger(symbol)

        if not is_triggered and not force_fetch:
            summary = (
                f"{comp_name} ({symbol}) is trading within standard volatility limits ({trigger_reason}). "
                "Stock-specific news query suppressed to preserve daily API budget for macro catalysts."
            )
            return CompanyNewsState(
                symbol=symbol.upper(),
                company_id=comp_id,
                company_name=comp_name,
                article_count=0,
                average_sentiment=0.0,
                sentiment_label="Neutral",
                sentiment_dispersion=0.0,
                catalyst_events=[],
                top_headlines=[],
                catalyst_summary=summary,
                fetch_suppressed=True,
                trigger_reason=trigger_reason,
                recent_price_move_1d=ret_1d,
                recent_price_move_3d=ret_3d,
            )

        # Fetch articles via client (Postgres cache first, then API)
        raw_articles = self.client.get_company_news(symbol, force_refresh=force_refresh)

        events: List[NewsEvent] = []
        sentiments: List[float] = []
        headlines: List[str] = []

        for art in raw_articles:
            event = self.catalyst_engine.classify_article(art, resolved_company=resolved)
            event_id = self.catalyst_engine.persist_event(event)
            if event_id:
                event.event_id = event_id
                self.event_study_engine.evaluate_event_returns(event)

            events.append(event)
            sentiments.append(event.entity_sentiment_score)
            if event.headline:
                headlines.append(event.headline)

        avg_sentiment = (sum(sentiments) / len(sentiments)) if sentiments else 0.0
        dispersion = statistics.pstdev(sentiments) if len(sentiments) > 1 else 0.0
        label = _sentiment_to_label(avg_sentiment)

        # Rich qualitative catalyst summary
        if events:
            top_catalyst = max(events, key=lambda e: e.importance_score)
            summary = (
                f"{comp_name} ({symbol}) triggered an event-driven news sweep ({trigger_reason}). "
                f"Overall tone is {label.lower()} ({avg_sentiment:+.2f}) across {len(events)} articles. "
                f"Key Catalyst: [{top_catalyst.severity_level}] {top_catalyst.headline}. "
                f"Mechanism: {top_catalyst.transmission_mechanism}"
            )
        else:
            summary = (
                f"{comp_name} ({symbol}) experienced price volatility ({trigger_reason}), "
                "but no immediate high-importance corporate news was identified in current feeds."
            )

        return CompanyNewsState(
            symbol=symbol.upper(),
            company_id=comp_id,
            company_name=comp_name,
            article_count=len(events),
            average_sentiment=avg_sentiment,
            sentiment_label=label,
            sentiment_dispersion=dispersion,
            catalyst_events=events,
            top_headlines=headlines[:5],
            catalyst_summary=summary,
            fetch_suppressed=False,
            trigger_reason=trigger_reason,
            recent_price_move_1d=ret_1d,
            recent_price_move_3d=ret_3d,
        )

    def get_market_news_state(self, force_refresh: bool = False) -> MarketNewsState:
        """
        Deep institutional analysis of broad market conditions, macro catalysts,
        and multi-channel economic transmission mechanisms.
        """
        # Fetch 4 primary institutional macro streams
        market_articles = self.client.get_market_news(force_refresh=force_refresh)
        crude_articles = self.client.get_topic_news("Crude Oil", query_type="macro", force_refresh=force_refresh)
        rbi_articles = self.client.get_topic_news("RBI repo rate", query_type="macro", force_refresh=force_refresh)
        fx_articles = self.client.get_topic_news("rupee USD INR", query_type="macro", force_refresh=force_refresh)

        macro_events: List[NewsEvent] = []
        market_sentiments: List[float] = []
        market_headlines: List[str] = []

        # Process market articles
        for art in market_articles:
            ev = self.catalyst_engine.classify_article(art, resolved_company=None)
            self.catalyst_engine.persist_event(ev)
            macro_events.append(ev)
            market_sentiments.append(ev.entity_sentiment_score)
            if ev.headline:
                market_headlines.append(ev.headline)

        # Process crude oil
        crude_scores = []
        for art in crude_articles:
            ev = self.catalyst_engine.classify_article(art, resolved_company=None)
            self.catalyst_engine.persist_event(ev)
            macro_events.append(ev)
            crude_scores.append(ev.entity_sentiment_score)

        # Process RBI
        rbi_scores = []
        for art in rbi_articles:
            ev = self.catalyst_engine.classify_article(art, resolved_company=None)
            self.catalyst_engine.persist_event(ev)
            macro_events.append(ev)
            rbi_scores.append(ev.entity_sentiment_score)

        # Process FX / USD-INR
        fx_scores = []
        for art in fx_articles:
            ev = self.catalyst_engine.classify_article(art, resolved_company=None)
            self.catalyst_engine.persist_event(ev)
            macro_events.append(ev)
            fx_scores.append(ev.entity_sentiment_score)

        avg_mkt_sentiment = (sum(market_sentiments) / len(market_sentiments)) if market_sentiments else 0.0
        crude_sent = (sum(crude_scores) / len(crude_scores)) if crude_scores else None
        rbi_sent = (sum(rbi_scores) / len(rbi_scores)) if rbi_scores else None
        fx_sent = (sum(fx_scores) / len(fx_scores)) if fx_scores else None

        sentiment_label = _sentiment_to_label(avg_mkt_sentiment)

        # Synthesize Macro Theme & Transmission Channels
        themes = []
        transmission_steps = []
        sector_vulnerabilities: Dict[str, str] = {}

        if crude_sent is not None and crude_sent < -0.1:
            themes.append("Energy Supply & Input-Cost Inflation")
            transmission_steps.append(
                "Elevated Crude Oil prices put upward pressure on domestic import bill, "
                "compressing gross margins for Automobiles, Paints, and Specialty Chemicals."
            )
            sector_vulnerabilities["Automobiles"] = "Negative input cost margin headwind"
            sector_vulnerabilities["Paints & Varnishes"] = "Gross margin compression risk"
            sector_vulnerabilities["Refineries & Exploration"] = "Upstream realization tailwind"

        if rbi_sent is not None:
            if rbi_sent < -0.1:
                themes.append("Monetary Tightening / Persistent Rate Headwinds")
                transmission_steps.append(
                    "Prolonged higher policy rates sustain borrowing costs, slowing credit expansion and discretionary real estate demand."
                )
                sector_vulnerabilities["Real Estate"] = "Mortgage affordability dampener"
                sector_vulnerabilities["Banking"] = "NIM compression risk on deposit repricing"
            elif rbi_sent > 0.1:
                themes.append("Accommodative Monetary Policy Outlook")
                transmission_steps.append("Dovish policy signals support rate-sensitive cyclicals and capital goods investment cycles.")
                sector_vulnerabilities["Banking"] = "Credit growth acceleration"

        if fx_sent is not None and fx_sent < -0.1:
            themes.append("Currency Depreciation Pressures")
            transmission_steps.append("Rupee depreciation creates relative earnings expansion for export-centric IT Services and Pharma.")
            sector_vulnerabilities["IT Services"] = "USD realization margin tailwind"
            sector_vulnerabilities["Pharmaceuticals"] = "Export revenue benefit"

        if not themes:
            themes.append("Domestic Corporate Earnings & Institutional Flow Consolidation")
            transmission_steps.append("Broad market trending in line with domestic institutional SIP inflows and steady corporate earnings.")

        macro_theme = " | ".join(themes)
        transmission_analysis = " ".join(transmission_steps)

        # Systemic Risk Assessment
        crit_count = sum(1 for e in macro_events if e.severity_level == "Critical / Systemic Shock")
        major_count = sum(1 for e in macro_events if e.severity_level == "Major Sector Shock")

        if crit_count >= 2:
            systemic_risk = "High"
        elif crit_count == 1 or major_count >= 3:
            systemic_risk = "Elevated"
        elif major_count >= 1:
            systemic_risk = "Moderate"
        else:
            systemic_risk = "Low"

        synthesis = (
            f"Broad Indian equity news environment is {sentiment_label.lower()} ({avg_mkt_sentiment:+.2f}) "
            f"with {systemic_risk.lower()} systemic risk. "
            f"Macro Dominance: {macro_theme}. "
            f"Tracked {len(macro_events)} multi-asset catalysts across Energy, Currency, and Monetary streams."
        )

        return MarketNewsState(
            macro_theme=macro_theme,
            overall_market_sentiment=avg_mkt_sentiment,
            sentiment_label=sentiment_label,
            active_macro_catalysts=macro_events,
            crude_oil_sentiment=crude_sent,
            currency_sentiment=fx_sent,
            interest_rate_sentiment=rbi_sent,
            market_headlines=market_headlines[:6],
            synthesis_summary=synthesis,
            transmission_analysis=transmission_analysis,
            systemic_risk_level=systemic_risk,
            sector_vulnerability_matrix=sector_vulnerabilities,
        )

    def find_anomalous_market_movers(self, threshold: float = 0.025) -> List[str]:
        """
        Scan database for equities that exhibited large daily moves (|ΔP| >= 2.5%)
        to identify event-driven news targets automatically.
        """
        try:
            conn = get_connection()
            with conn.cursor() as cur:
                # Find stocks with latest 1D return exceeding threshold
                cur.execute(
                    """
                    WITH ranked_prices AS (
                        SELECT
                            c.symbol,
                            ph.close_price,
                            ph.candle_datetime,
                            ROW_NUMBER() OVER(PARTITION BY ph.company_id ORDER BY ph.candle_datetime DESC) as rn
                        FROM price_history ph
                        JOIN companies c ON ph.company_id = c.company_id
                        WHERE ph.timeframe = '1D'
                    ),
                    moves AS (
                        SELECT
                            p1.symbol,
                            (p1.close_price - p2.close_price) / p2.close_price as return_1d
                        FROM ranked_prices p1
                        JOIN ranked_prices p2 ON p1.symbol = p2.symbol AND p2.rn = 2
                        WHERE p1.rn = 1
                    )
                    SELECT symbol
                    FROM moves
                    WHERE ABS(return_1d) >= %s
                    ORDER BY ABS(return_1d) DESC
                    LIMIT 5;
                    """,
                    (threshold,),
                )
                rows = cur.fetchall()
            conn.close()
            return [r[0] for r in rows]
        except Exception as e:
            logger.error(f"Failed to find anomalous market movers: {e}")
            return []

    def run_analysis(
        self,
        symbols: Optional[List[str]] = None,
        force_refresh: bool = False,
    ) -> NewsIntelligenceReport:
        """
        Execute comprehensive news intelligence sweep.
        1. Prioritizes Macro & Market-Moving Events first and foremost.
        2. Only queries stock-specific news for equities that demonstrated abnormal price action.
        3. Strictly qualitative intelligence for reasoning; ZERO buy/sell recommendations.
        """
        # 1. Macro Analysis (Top Priority)
        m_state = self.get_market_news_state(force_refresh=force_refresh)
        all_events: List[NewsEvent] = list(m_state.active_macro_catalysts)

        # 2. Candidate Stock Selection (Move-driven only)
        if symbols is not None:
            candidate_symbols = symbols
        else:
            # Auto-detect stocks with anomalous moves, rather than querying arbitrary static stocks!
            candidate_symbols = self.find_anomalous_market_movers(threshold=0.025)

        company_states: Dict[str, CompanyNewsState] = {}
        for sym in candidate_symbols:
            c_state = self.get_company_news_state(sym, force_refresh=force_refresh)
            company_states[sym] = c_state
            if not c_state.fetch_suppressed:
                all_events.extend(c_state.catalyst_events)

        # 3. Quota Status
        quota = self.client.get_quota_status()

        # 4. Strategic Narrative Synthesis
        active_comps = [s for s, state in company_states.items() if not state.fetch_suppressed]
        suppressed_comps = [s for s, state in company_states.items() if state.fetch_suppressed]

        exec_summary = (
            f"Macro News & Catalyst Synthesis as of {date.today()}: "
            f"Systemic Risk is {m_state.systemic_risk_level.upper()} with broad market sentiment {m_state.sentiment_label} "
            f"({m_state.overall_market_sentiment:+.2f}). Dominant Macro Drivers: '{m_state.macro_theme}'. "
            f"Economic Transmission: {m_state.transmission_analysis} "
            f"Stock-specific news evaluation: {len(active_comps)} anomalous movers analyzed "
            f"({', '.join(active_comps) if active_comps else 'None'}), while {len(suppressed_comps)} stocks "
            f"were suppressed due to normal volatility, conserving daily API quota. "
            f"Total {len(all_events)} high-impact catalysts tracked. "
            f"Provider quota remaining: {quota['remaining_calls']}/{quota['max_daily_calls']} calls."
        )

        return NewsIntelligenceReport(
            as_of_date=date.today(),
            market_news_state=m_state,
            company_states=company_states,
            all_recent_events=all_events,
            quota_status=quota,
            executive_summary=exec_summary,
        )
