"""
Catalyst Classification, Financial Impact & Multi-Entity Transmission Engine

Core Responsibilities:
1. Classifies news into corporate/macro catalysts.
2. Strictly separates linguistic article sentiment from economic financial impact.
3. Generates multi-entity asymmetric financial impact records (direction, magnitude 0-100, confidence, horizon, reason).
4. Persists structured catalyst events in PostgreSQL `news_events`.
"""

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.agents.news.schema import EntityImpact, HistoricalReaction, NewsEvent
from backend.database.connection import get_connection

logger = logging.getLogger(__name__)

# Keyword taxonomy for catalyst detection
CORPORATE_PATTERNS = [
    ("earnings_beat", r"\b(profit surges|profit jumps|net profit up|beats estimates|earnings beat|strong quarterly|q[1-4] profit rises)\b", 80),
    ("earnings_miss", r"\b(profit falls|profit drops|net loss|misses estimates|earnings miss|margin squeeze|disappointing q[1-4])\b", 80),
    ("order_win", r"\b(bags order|bags\s+(?:\S+\s+){0,4}contract|wins\s+(?:\S+\s+){0,4}contract|secures\s+(?:\S+\s+){0,4}order|deal worth|wins bid|secures contract|order book|major deal)\b", 75),
    ("regulatory_action", r"\b(sebi|rbi penalty|show cause notice|ed raid|investigation|regulatory probe|penalty imposed|compliance breach)\b", 85),
    ("merger_acquisition", r"\b(acquisition|to acquire|buys stake|merger|takeover|buys out|amalgamation)\b", 75),
    ("management_change", r"\b(resigns|steps down|new ceo|appointed md|board changes|leadership change|elevated to)\b", 65),
    ("capacity_expansion", r"\b(capex|new plant|commissions facility|expansion plan|doubles capacity|new factory)\b", 65),
]

MACRO_PATTERNS = [
    ("interest_rate_decision", r"\b(rbi|mpc|repo rate|rate hike|rate cut|interest rate decision|fed rate|monetary policy)\b", 85),
    ("crude_shock", r"\b(crude oil|brent crude|wti|opec|oil prices rally|oil prices plunge|petrol|diesel prices)\b", 85),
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


class CatalystEngine:
    """
    Classifies news articles into financial catalysts and evaluates
    per-entity economic impact (direction, magnitude, confidence, reason).
    """

    def __init__(self):
        pass

    def classify_article(
        self,
        article: Dict[str, Any],
        resolved_company: Optional[Dict[str, Any]] = None,
    ) -> NewsEvent:
        """
        Analyze article title, snippet, and entities to extract a structured NewsEvent
        with explicit multi-entity financial impact.
        """
        title = article.get("title", "")
        snippet = article.get("snippet") or article.get("description") or ""
        text = f"{title} {snippet}".lower()
        source = article.get("source", "").lower()

        # 1. Extract linguistic article/entity sentiment (-1.0 to +1.0)
        article_sentiment = 0.0
        entities = article.get("entities", [])
        if resolved_company and entities:
            sym = resolved_company.get("symbol")
            for ent in entities:
                ent_sym = (ent.get("symbol") or "").split(".")[0].upper()
                if ent_sym == sym:
                    article_sentiment = float(ent.get("sentiment_score", 0.0))
                    break
        elif entities:
            scores = [float(e.get("sentiment_score", 0.0)) for e in entities if "sentiment_score" in e]
            if scores:
                article_sentiment = sum(scores) / len(scores)

        # 2. Identify catalyst category & type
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

        # Importance calculation (source credibility + extremity)
        importance = base_importance
        if any(s in source for s in CREDIBLE_SOURCES):
            importance += 5
        if abs(article_sentiment) >= 0.5:
            importance += 10
        importance = max(10, min(100, importance))

        # 3. Multi-Entity Asymmetric Financial Impact Generation
        primary_impact, entity_impacts = self._generate_financial_impacts(
            cat_type=cat_type,
            title=title,
            text=text,
            article_sentiment=article_sentiment,
            importance=importance,
            resolved_company=resolved_company,
        )

        # 4. Parse timestamp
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
            article_sentiment_score=round(article_sentiment, 4),
            importance_score=importance,
            primary_impact=primary_impact,
            entity_impacts=entity_impacts,
            historical_reaction=HistoricalReaction(status="UNAVAILABLE"),
            article_uuid=article.get("uuid"),
            company_id=resolved_company.get("company_id") if resolved_company else None,
            symbol=resolved_company.get("symbol") if resolved_company else None,
            sector_id=resolved_company.get("sector_id") if resolved_company else None,
            published_at=published_at,
            url=article.get("url"),
            source_name=article.get("source"),
        )

    def _generate_financial_impacts(
        self,
        cat_type: str,
        title: str,
        text: str,
        article_sentiment: float,
        importance: int,
        resolved_company: Optional[Dict[str, Any]],
    ) -> Tuple[EntityImpact, List[EntityImpact]]:
        """
        Determines financial impact direction, magnitude (0-100), confidence,
        and economic rationale across primary and secondary affected entities.
        """
        entity_impacts: List[EntityImpact] = []

        if resolved_company:
            comp_name = resolved_company.get("company_name", resolved_company.get("symbol", "Company"))
            sector_name = resolved_company.get("sector_name", "Corporate Sector")

            if cat_type == "earnings_beat":
                primary = EntityImpact(
                    entity_name=comp_name,
                    entity_type="company",
                    direction="VERY_POSITIVE" if article_sentiment > 0.4 else "POSITIVE",
                    magnitude=min(95, importance + 5),
                    confidence=0.90,
                    time_horizon="1-4W",
                    reason="Operating quarterly earnings surpassed consensus estimates, prompting institutional upgrade cycles.",
                )
                entity_impacts.append(primary)
                entity_impacts.append(EntityImpact(
                    entity_name=sector_name,
                    entity_type="sector",
                    direction="POSITIVE",
                    magnitude=max(40, importance - 20),
                    confidence=0.75,
                    time_horizon="1-4W",
                    reason="Leadership earnings beat signals operational resilience across peer sub-industry.",
                ))

            elif cat_type == "earnings_miss":
                primary = EntityImpact(
                    entity_name=comp_name,
                    entity_type="company",
                    direction="VERY_NEGATIVE" if article_sentiment < -0.4 else "NEGATIVE",
                    magnitude=min(95, importance + 5),
                    confidence=0.90,
                    time_horizon="1-4W",
                    reason="Quarterly revenue or margin compression missed street projections, triggering target multiple de-rating.",
                )
                entity_impacts.append(primary)

            elif cat_type == "order_win":
                primary = EntityImpact(
                    entity_name=comp_name,
                    entity_type="company",
                    direction="POSITIVE",
                    magnitude=importance,
                    confidence=0.88,
                    time_horizon="1-4W",
                    reason="Significant contract accretion bolsters multi-year revenue visibility and order book duration.",
                )
                entity_impacts.append(primary)

            elif cat_type == "regulatory_action":
                primary = EntityImpact(
                    entity_name=comp_name,
                    entity_type="company",
                    direction="VERY_NEGATIVE",
                    magnitude=max(80, importance),
                    confidence=0.92,
                    time_horizon="1-3M",
                    reason="Statutory regulatory probe or penalty introduces compliance overhang, legal uncertainty, and potential operational restrictions.",
                )
                entity_impacts.append(primary)

            elif cat_type == "capacity_expansion":
                primary = EntityImpact(
                    entity_name=comp_name,
                    entity_type="company",
                    direction="POSITIVE",
                    magnitude=importance - 10,
                    confidence=0.80,
                    time_horizon="1-3M",
                    reason="Capex and facility expansion signals sustained demand visibility and long-term volume growth.",
                )
                entity_impacts.append(primary)

            elif cat_type == "merger_acquisition":
                primary = EntityImpact(
                    entity_name=comp_name,
                    entity_type="company",
                    direction="MIXED",
                    magnitude=importance,
                    confidence=0.75,
                    time_horizon="1-3M",
                    reason="Scale and synergy benefits counterbalanced by balance-sheet leverage expansion and integration execution risks.",
                )
                entity_impacts.append(primary)

            elif cat_type == "management_change":
                primary = EntityImpact(
                    entity_name=comp_name,
                    entity_type="company",
                    direction="UNCERTAIN",
                    magnitude=importance - 15,
                    confidence=0.70,
                    time_horizon="1-3M",
                    reason="Senior executive turnover introduces transitional uncertainty until future strategic roadmaps are validated.",
                )
                entity_impacts.append(primary)

            else:  # corporate_general
                direction = "POSITIVE" if article_sentiment >= 0.15 else ("NEGATIVE" if article_sentiment <= -0.15 else "NEUTRAL")
                primary = EntityImpact(
                    entity_name=comp_name,
                    entity_type="company",
                    direction=direction,
                    magnitude=max(35, importance - 15),
                    confidence=0.70,
                    time_horizon="1-5D",
                    reason="Corporate development with localized operational relevance to company fundamentals.",
                )
                entity_impacts.append(primary)

            return primary, entity_impacts

        # Macro Catalyst Impacts (Asymmetric Multi-Entity Evaluation)
        if cat_type == "crude_shock":
            # Is crude rising or falling?
            is_spike = not any(w in text for w in ["plunge", "drops", "slumps", "falls", "slides", "cools"])
            if is_spike:
                primary = EntityImpact(
                    entity_name="Automobiles Sector",
                    entity_type="sector",
                    direction="NEGATIVE",
                    magnitude=82,
                    confidence=0.89,
                    time_horizon="1-4W",
                    reason="Higher crude prices increase transportation and input costs, creating margin pressure.",
                )
                entity_impacts.extend([
                    primary,
                    EntityImpact(
                        entity_name="Paints & Coatings",
                        entity_type="sector",
                        direction="VERY_NEGATIVE",
                        magnitude=86,
                        confidence=0.90,
                        time_horizon="1-4W",
                        reason="Crude oil derivatives represent >50% of raw material input costs for paint manufacturers.",
                    ),
                    EntityImpact(
                        entity_name="Aviation Sector",
                        entity_type="sector",
                        direction="VERY_NEGATIVE",
                        magnitude=88,
                        confidence=0.92,
                        time_horizon="1-4W",
                        reason="Aviation Turbine Fuel (ATF) directly drives operational expenditure.",
                    ),
                    EntityImpact(
                        entity_name="Oil & Gas Explorers",
                        entity_type="sector",
                        direction="POSITIVE",
                        magnitude=75,
                        confidence=0.85,
                        time_horizon="1-4W",
                        reason="Higher upstream realization directly expands upstream exploration and production margins.",
                    ),
                    EntityImpact(
                        entity_name="Indian Equities (Broad Market)",
                        entity_type="market",
                        direction="NEGATIVE",
                        magnitude=70,
                        confidence=0.85,
                        time_horizon="1-4W",
                        reason="Elevates national import bill, widens trade deficit, and constrains RBI monetary easing flexibility.",
                    ),
                ])
            else:
                primary = EntityImpact(
                    entity_name="Automobiles Sector",
                    entity_type="sector",
                    direction="POSITIVE",
                    magnitude=75,
                    confidence=0.85,
                    time_horizon="1-4W",
                    reason="Declining crude relieves operating transportation costs and eases logistics margin drag.",
                )
                entity_impacts.extend([
                    primary,
                    EntityImpact(
                        entity_name="Paints & Coatings",
                        entity_type="sector",
                        direction="VERY_POSITIVE",
                        magnitude=82,
                        confidence=0.88,
                        time_horizon="1-4W",
                        reason="Falling crude derivative prices lead to gross margin expansion.",
                    ),
                    EntityImpact(
                        entity_name="Oil & Gas Explorers",
                        entity_type="sector",
                        direction="NEGATIVE",
                        magnitude=70,
                        confidence=0.80,
                        time_horizon="1-4W",
                        reason="Lower crude realizations reduce upstream exploration cash flows.",
                    ),
                ])

        elif cat_type == "interest_rate_decision":
            is_hike = any(w in text for w in ["hike", "raises", "tightening", "hawkish"])
            if is_hike:
                primary = EntityImpact(
                    entity_name="Banking & Financials",
                    entity_type="sector",
                    direction="NEGATIVE",
                    magnitude=75,
                    confidence=0.85,
                    time_horizon="1-4W",
                    reason="Higher policy rates elevate funding costs and raise credit cost/NPA risks on retail loan books.",
                )
                entity_impacts.extend([
                    primary,
                    EntityImpact(
                        entity_name="Real Estate",
                        entity_type="sector",
                        direction="VERY_NEGATIVE",
                        magnitude=80,
                        confidence=0.88,
                        time_horizon="1-3M",
                        reason="Mortgage rate increases reduce housing affordability and dampen retail home sales.",
                    ),
                    EntityImpact(
                        entity_name="Automobiles",
                        entity_type="sector",
                        direction="NEGATIVE",
                        magnitude=70,
                        confidence=0.82,
                        time_horizon="1-4W",
                        reason="Higher vehicle financing rates dampen consumer purchase intent.",
                    ),
                ])
            else:
                primary = EntityImpact(
                    entity_name="Banking & Financials",
                    entity_type="sector",
                    direction="POSITIVE",
                    magnitude=74,
                    confidence=0.86,
                    time_horizon="1-4W",
                    reason="Accommodative monetary stance or rate pause supports credit growth without deposit repricing shocks.",
                )
                entity_impacts.extend([
                    primary,
                    EntityImpact(
                        entity_name="Real Estate",
                        entity_type="sector",
                        direction="POSITIVE",
                        magnitude=76,
                        confidence=0.84,
                        time_horizon="1-3M",
                        reason="Stable/lower mortgage rates stimulate residential and commercial property absorption.",
                    ),
                    EntityImpact(
                        entity_name="Automobiles",
                        entity_type="sector",
                        direction="POSITIVE",
                        magnitude=68,
                        confidence=0.80,
                        time_horizon="1-4W",
                        reason="Accessible retail auto finance conditions boost volume sales.",
                    ),
                ])

        elif cat_type == "currency_volatility":
            is_depreciation = any(w in text for w in ["falls", "slides", "depreciates", "slumps", "record low", "weakens"])
            if is_depreciation:
                primary = EntityImpact(
                    entity_name="IT Services Sector",
                    entity_type="sector",
                    direction="POSITIVE",
                    magnitude=78,
                    confidence=0.86,
                    time_horizon="1-4W",
                    reason="Rupee depreciation enhances rupee realizations for dollar/euro denominated software export contracts.",
                )
                entity_impacts.extend([
                    primary,
                    EntityImpact(
                        entity_name="Pharmaceuticals",
                        entity_type="sector",
                        direction="POSITIVE",
                        magnitude=72,
                        confidence=0.82,
                        time_horizon="1-4W",
                        reason="Export realization margin expansion on formulations sold in US and European markets.",
                    ),
                    EntityImpact(
                        entity_name="Capital Goods & Importers",
                        entity_type="sector",
                        direction="NEGATIVE",
                        magnitude=68,
                        confidence=0.78,
                        time_horizon="1-4W",
                        reason="Landed rupee costs of imported equipment and raw commodities increase.",
                    ),
                ])
            else:
                primary = EntityImpact(
                    entity_name="IT Services Sector",
                    entity_type="sector",
                    direction="NEGATIVE",
                    magnitude=70,
                    confidence=0.80,
                    time_horizon="1-4W",
                    reason="Rupee strengthening dampens operating margins on overseas foreign currency billings.",
                )
                entity_impacts.append(primary)

        elif cat_type == "geopolitical_tension":
            primary = EntityImpact(
                entity_name="Indian Equities (Broad Market)",
                entity_type="market",
                direction="NEGATIVE",
                magnitude=75,
                confidence=0.85,
                time_horizon="1-4W",
                reason="Heightened geopolitical risk drives global flight to safety, capital outflows, and elevated equity risk premia.",
            )
            entity_impacts.extend([
                primary,
                EntityImpact(
                    entity_name="Defense & Aerospace",
                    entity_type="sector",
                    direction="POSITIVE",
                    magnitude=70,
                    confidence=0.80,
                    time_horizon="1-3M",
                    reason="Geopolitical instability accelerates domestic defense procurement allocations.",
                ),
            ])

        else:  # macro_general
            direction = "POSITIVE" if article_sentiment >= 0.15 else ("NEGATIVE" if article_sentiment <= -0.15 else "NEUTRAL")
            primary = EntityImpact(
                entity_name="Indian Equities (Broad Market)",
                entity_type="market",
                direction=direction,
                magnitude=importance,
                confidence=0.72,
                time_horizon="1-5D",
                reason="Broad macroeconomic headline shaping institutional liquidity sentiment.",
            )
            entity_impacts.append(primary)

        return primary, entity_impacts

    def persist_event(self, event: NewsEvent) -> Optional[int]:
        """
        Save NewsEvent into PostgreSQL `news_events` table linked to news_articles.
        Returns the generated event_id.
        """
        try:
            conn = get_connection()
            with conn.cursor() as cur:
                article_id = None
                if event.article_uuid:
                    cur.execute(
                        "SELECT article_id FROM news_articles WHERE external_uuid = %s;",
                        (event.article_uuid,),
                    )
                    row = cur.fetchone()
                    if row:
                        article_id = row[0]

                # Map direction to expected_impact column for database compatibility
                d = event.primary_impact.direction
                expected_impact = "Positive" if "POSITIVE" in d else ("Negative" if "NEGATIVE" in d else "Neutral")

                cur.execute(
                    """
                    INSERT INTO news_events (
                        article_id, company_id, sector_id, symbol,
                        event_category, catalyst_type, headline,
                        entity_sentiment_score, importance_score,
                        expected_impact, expected_horizon
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
                        event.article_sentiment_score,
                        event.importance_score,
                        expected_impact,
                        event.primary_impact.time_horizon,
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
