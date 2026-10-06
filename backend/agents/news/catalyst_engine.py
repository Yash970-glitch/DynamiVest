"""
Catalyst Classification & Importance Scoring Engine

Extracts actionable corporate and macro catalyst events from normalized
news articles and entity sentiment signals. Persists structured events to
the `news_events` PostgreSQL table.
"""

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.agents.news.schema import NewsEvent
from backend.database.connection import get_connection

logger = logging.getLogger(__name__)

# Keyword taxonomy for catalyst detection
CORPORATE_PATTERNS = [
    ("earnings_beat", r"\b(profit surges|profit jumps|net profit up|beats estimates|earnings beat|strong quarterly|q[1-4] profit rises)\b", 80),
    ("earnings_miss", r"\b(profit falls|profit drops|net loss|misses estimates|earnings miss|margin squeeze|disappointing q[1-4])\b", 80),
    ("order_win", r"\b(bags order|wins contract|secures order|deal worth|wins bid|secures contract|order book)\b", 70),
    ("regulatory_action", r"\b(sebi|rbi penalty|show cause notice|ed raid|investigation|regulatory probe|penalty imposed|compliance breach)\b", 85),
    ("merger_acquisition", r"\b(acquisition|to acquire|buys stake|merger|takeover|buys out|amalgamation)\b", 75),
    ("management_change", r"\b(resigns|steps down|new ceo|appointed md|board changes|leadership change|elevated to)\b", 65),
    ("capacity_expansion", r"\b(capex|new plant|commissions facility|expansion plan|doubles capacity|new factory)\b", 65),
]

MACRO_PATTERNS = [
    ("interest_rate_decision", r"\b(rbi|mpc|repo rate|rate hike|rate cut|interest rate decision|fed rate|monetary policy)\b", 85),
    ("crude_shock", r"\b(crude oil|brent crude|wti|opec|oil prices rally|oil prices plunge|petrol|diesel prices)\b", 80),
    ("currency_volatility", r"\b(rupee slides|rupee falls|usd inr|dollar index|forex reserves|rupee strengthens)\b", 75),
    ("inflation_data", r"\b(cpi inflation|retail inflation|wpi inflation|price pressure|cooling inflation)\b", 75),
    ("geopolitical_tension", r"\b(geopolitical|middle east conflict|tariffs|trade war|sanctions|border tensions)\b", 80),
]

CREDIBLE_SOURCES = {
    "economictimes.indiatimes.com",
    "thehindubusinessline.com",
    "business-standard.com",
    "livemint.com",
    "moneycontrol.com",
    "reuters.com",
    "bloomberg.com",
}


CATALYST_TRANSMISSION_TAXONOMY = {
    "crude_shock": {
        "mechanism": "Crude oil shocks elevate India's trade deficit and import bill, fueling headline/WPI inflation and restricting RBI's monetary easing flexibility. Input cost spikes squeeze operating margins in transportation, paints, tires, and specialty chemicals.",
        "sectors": ["Refineries & Marketing", "Automobiles", "Paints & Varnishes", "Aviation", "Specialty Chemicals"],
        "assets": ["Crude Oil Futures", "USD/INR", "Indian Equities", "Sovereign Yields"],
        "implications": "Negative for input-cost heavy domestic cyclicals; margin expansion for upstream oil explorers; potential pressure on high-beta equities.",
    },
    "interest_rate_decision": {
        "mechanism": "Policy rate decisions and MPC stance directly shift short-term benchmark yields, reset floating-rate borrowing costs across retail and corporate loan books, and alter equity discount rates (WACC).",
        "sectors": ["Banking & Financial Services", "Real Estate & Construction", "Automobiles", "Capital Goods"],
        "assets": ["10Y Benchmark G-Sec Yields", "Bank Nifty", "USD/INR"],
        "implications": "Dovish stance supports credit growth and multiple expansion; hawkish posture dampens rate-sensitive sectors and discretionary consumption.",
    },
    "currency_volatility": {
        "mechanism": "Depreciation of INR elevates landed rupee costs of imported commodities and energy while providing top-line realization expansion for export-oriented services and healthcare.",
        "sectors": ["IT Services & Consulting", "Pharmaceuticals", "Refineries", "Electronics Manufacturing"],
        "assets": ["USD/INR Spot", "Nifty IT", "Nifty Pharma"],
        "implications": "Currency weakness provides defensive hedging in export leaders; headwind for net-importing domestic manufacturers.",
    },
    "inflation_data": {
        "mechanism": "Elevated retail (CPI) or wholesale (WPI) inflation erodes disposable household purchasing power, delays central bank rate cuts, and compresses gross margins across consumer staples.",
        "sectors": ["FMCG / Consumer Staples", "Retail", "Durables", "Banking"],
        "assets": ["Indian Equities", "Sovereign Debt", "Consumer Confidence Index"],
        "implications": "Sticky inflation limits discretionary volume growth; favors price-inelastic defensive staples leaders.",
    },
    "geopolitical_tension": {
        "mechanism": "Heightened geopolitical conflict drives safe-haven flight into Gold and US dollars, disrupting international shipping lanes and elevating systemic volatility premia.",
        "sectors": ["Metals & Mining", "Defense & Aerospace", "Energy", "Logistics & Shipping"],
        "assets": ["Gold Futures", "Crude Oil", "India VIX", "Broad Market Equities"],
        "implications": "Flight to quality; elevated India VIX; outperformance in precious metals and domestic defense counters; vulnerability in high-beta cyclicals.",
    },
    "regulatory_action": {
        "mechanism": "Enforcement actions by statutory watchdogs (SEBI, RBI, ED, CCI) impose governance discounts, operational restrictions, and potential financial fines.",
        "sectors": ["Target Company Sector", "Private Financials", "Fintech / Payments"],
        "assets": ["Target Equity", "Sector Index"],
        "implications": "Direct equity valuation de-rating until regulatory remediation is formally confirmed.",
    },
    "earnings_beat": {
        "mechanism": "Positive operational surprise relative to street consensus initiates an earnings upgrade cycle, prompting institutional accumulation.",
        "sectors": ["Target Company Sector"],
        "assets": ["Target Equity"],
        "implications": "Short-to-medium term momentum support; multiple rerating if guidance is revised upwards.",
    },
    "earnings_miss": {
        "mechanism": "Operating margin compression or revenue miss initiates analyst downgrade cycles and institutional de-risking.",
        "sectors": ["Target Company Sector"],
        "assets": ["Target Equity"],
        "implications": "Downward multiple repricing; target stock vulnerable to momentum breakdowns.",
    },
    "order_win": {
        "mechanism": "Commercial contract accretions bolster multi-year revenue visibility, improve order book-to-bill ratios, and solidify projected cash flows.",
        "sectors": ["Target Company Sector", "Capital Goods", "Infrastructure", "Defense"],
        "assets": ["Target Equity"],
        "implications": "Increases fundamental revenue growth visibility; supportive of 1-3 month institutional accumulation.",
    },
    "merger_acquisition": {
        "mechanism": "Corporate consolidation shifts competitive dynamics, creates synergy potential, but introduces near-term balance sheet leverage and integration execution risk.",
        "sectors": ["Target Company Sector"],
        "assets": ["Target Equity", "Acquiring Entity"],
        "implications": "Immediate re-rating depends on transaction multiple fairness and balance sheet debt expansion.",
    },
    "management_change": {
        "mechanism": "Executive departures introduce governance uncertainty, while veteran appointments can catalyze operational turnaround expectations.",
        "sectors": ["Target Company Sector"],
        "assets": ["Target Equity"],
        "implications": "Initial volatility until capital allocation strategy is reaffirmed.",
    },
    "capacity_expansion": {
        "mechanism": "Capital expenditure announcements indicate management confidence in medium-term industry volume demand and market share gains.",
        "sectors": ["Target Company Sector", "Capital Goods"],
        "assets": ["Target Equity"],
        "implications": "Long-term earnings accretive; capital deployment efficiency monitored by institutions.",
    },
    "macro_general": {
        "mechanism": "Broad macroeconomic development affecting aggregate market liquidity, institutional risk appetite, and domestic market direction.",
        "sectors": ["Broad Equities", "Banking", "Capital Goods"],
        "assets": ["Nifty 50", "Nifty 500", "India VIX"],
        "implications": "Dictates broad benchmark trend momentum and institutional liquidity flows.",
    },
    "corporate_general": {
        "mechanism": "Specific corporate operational or strategic update without systemic macro or multi-sector spillover.",
        "sectors": ["Target Company Sector"],
        "assets": ["Target Equity"],
        "implications": "Company-specific news flow; minimal broader market spillover.",
    },
}


class CatalystEngine:
    """
    Classifies news articles into corporate/macro catalysts, computes importance
    scores, extracts institutional transmission mechanics, and manages news_events database persistence.
    """

    def __init__(self):
        pass

    def classify_article(
        self,
        article: Dict[str, Any],
        resolved_company: Optional[Dict[str, Any]] = None,
    ) -> NewsEvent:
        """
        Analyze article title, snippet, and entities to extract a rich, structured NewsEvent.
        """
        title = article.get("title", "")
        snippet = article.get("snippet") or article.get("description") or ""
        text = f"{title} {snippet}".lower()
        source = article.get("source", "").lower()

        # Extract entity sentiment if present
        entity_sentiment = 0.0
        entities = article.get("entities", [])
        if resolved_company and entities:
            sym = resolved_company.get("symbol")
            for ent in entities:
                ent_sym = (ent.get("symbol") or "").split(".")[0].upper()
                if ent_sym == sym:
                    entity_sentiment = float(ent.get("sentiment_score", 0.0))
                    break
        elif entities:
            scores = [float(e.get("sentiment_score", 0.0)) for e in entities if "sentiment_score" in e]
            if scores:
                entity_sentiment = sum(scores) / len(scores)

        # 1. Determine Catalyst Category & Type
        cat_type = None
        base_importance = 50
        category = "Corporate" if resolved_company else "Market"

        if resolved_company:
            for c_type, pattern, importance in CORPORATE_PATTERNS:
                if re.search(pattern, text):
                    cat_type = c_type
                    base_importance = importance
                    break
            if not cat_type:
                cat_type = "corporate_general"
                base_importance = 45
        else:
            for m_type, pattern, importance in MACRO_PATTERNS:
                if re.search(pattern, text):
                    cat_type = m_type
                    base_importance = importance
                    category = "Macro"
                    break
            if not cat_type:
                cat_type = "macro_general"
                base_importance = 40
                category = "Market"

        # 2. Importance Scoring adjustments
        importance = base_importance
        # Credibility boost
        if any(s in source for s in CREDIBLE_SOURCES):
            importance += 5
        # Sentiment extremity boost
        if abs(entity_sentiment) >= 0.5:
            importance += 10
        importance = max(10, min(100, importance))

        # 3. Expected Impact
        if cat_type in ("regulatory_action", "geopolitical_tension") and abs(entity_sentiment) < 0.2:
            expected_impact = "Volatile"
        elif entity_sentiment >= 0.15:
            expected_impact = "Positive"
        elif entity_sentiment <= -0.15:
            expected_impact = "Negative"
        else:
            expected_impact = "Neutral"

        # 4. Expected Horizon
        if cat_type in ("regulatory_action", "management_change", "capacity_expansion"):
            expected_horizon = "1-3M"
        elif cat_type in ("earnings_beat", "earnings_miss", "order_win", "merger_acquisition"):
            expected_horizon = "1-4W"
        else:
            expected_horizon = "1-5D"

        # 5. Institutional Transmission Mechanics & Severity
        tax_info = CATALYST_TRANSMISSION_TAXONOMY.get(cat_type, CATALYST_TRANSMISSION_TAXONOMY["macro_general"])
        transmission = tax_info["mechanism"]
        impacted_sectors = list(tax_info["sectors"])
        if resolved_company and resolved_company.get("sector_name"):
            # Replace placeholder with specific sector
            impacted_sectors = [resolved_company["sector_name"]]
        impacted_assets = list(tax_info["assets"])
        second_order = tax_info["implications"]

        if importance >= 80:
            severity = "Critical / Systemic Shock"
        elif importance >= 65:
            severity = "Major Sector Shock"
        elif importance >= 45:
            severity = "Moderate Catalyst"
        else:
            severity = "Low / Market Noise"

        # Rich narrative synthesis
        source_label = article.get("source") or "Financial Media"
        clean_snippet = snippet.strip() if snippet else "No detailed snippet provided."
        narrative = f"{title}. {clean_snippet} (Reported via {source_label})."

        # Parse published_at
        pub_str = article.get("published_at")
        published_at = None
        if pub_str:
            try:
                published_at = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
            except Exception:
                published_at = datetime.now(timezone.utc)

        return NewsEvent(
            headline=title,
            event_category=category,
            catalyst_type=cat_type,
            entity_sentiment_score=round(entity_sentiment, 4),
            importance_score=importance,
            expected_impact=expected_impact,
            expected_horizon=expected_horizon,
            narrative_summary=narrative,
            transmission_mechanism=transmission,
            impacted_sectors=impacted_sectors,
            impacted_asset_classes=impacted_assets,
            severity_level=severity,
            second_order_implications=second_order,
            article_uuid=article.get("uuid"),
            company_id=resolved_company.get("company_id") if resolved_company else None,
            symbol=resolved_company.get("symbol") if resolved_company else None,
            sector_id=resolved_company.get("sector_id") if resolved_company else None,
            published_at=published_at,
            url=article.get("url"),
            source_name=article.get("source"),
        )

    def persist_event(self, event: NewsEvent) -> Optional[int]:
        """
        Save NewsEvent into PostgreSQL `news_events` table linked to news_articles.
        Returns the generated event_id.
        """
        try:
            conn = get_connection()
            with conn.cursor() as cur:
                # Find article_id from news_articles by external_uuid if available
                article_id = None
                if event.article_uuid:
                    cur.execute(
                        "SELECT article_id FROM news_articles WHERE external_uuid = %s;",
                        (event.article_uuid,),
                    )
                    row = cur.fetchone()
                    if row:
                        article_id = row[0]

                cur.execute(
                    """
                    INSERT INTO news_events (
                        article_id, company_id, sector_id, symbol,
                        event_category, catalyst_type, headline,
                        entity_sentiment_score, importance_score,
                        expected_impact, expected_horizon,
                        observed_return_1d, observed_return_5d, observed_return_20d
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING event_id;
                    """,
                    (
                        article_id,
                        event.company_id,
                        event.sector_id,
                        event.symbol,
                        event.event_category,
                        event.catalyst_type,
                        event.headline,
                        event.entity_sentiment_score,
                        event.importance_score,
                        event.expected_impact,
                        event.expected_horizon,
                        event.observed_return_1d,
                        event.observed_return_5d,
                        event.observed_return_20d,
                    ),
                )
                res = cur.fetchone()
                event_id = res[0] if res else None
                conn.commit()
                event.event_id = event_id
                return event_id
        except Exception as e:
            logger.error(f"Failed to persist news event '{event.headline[:40]}': {e}")
            return None
        finally:
            conn.close()
