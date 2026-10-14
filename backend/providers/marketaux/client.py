"""
Marketaux Financial News Provider Client

Handles network communication with the Marketaux API, enforcing:
1. Strict 24-hour API call quota tracking via the `news_api_usage` PostgreSQL table.
2. Intelligent local caching with adaptive TTL via the `news_articles` PostgreSQL table.
3. Cache-first strategy to prevent wasting free-tier API calls (100 calls/day, 3 articles/call).
"""

import json
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import requests

from backend.config.settings import (
    MARKETAUX_API_KEY,
    MARKETAUX_BASE_URL,
    REQUEST_TIMEOUT,
)
from backend.database.connection import get_connection

logger = logging.getLogger(__name__)

# Adaptive TTL configurations (in minutes)
DEFAULT_TTL_MINUTES = {
    "company": 30,
    "market": 30,
    "macro": 60,
    "sector": 60,
    "topic": 60,
    "historical": 1440,  # 24 hours
}


class MarketauxClient:
    """
    Robust client for Marketaux API with PostgreSQL quota tracking and caching.
    """

    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        self.api_key = api_key or MARKETAUX_API_KEY
        self.base_url = (base_url or MARKETAUX_BASE_URL or "https://api.marketaux.com/v1").rstrip("/")
        self.timeout = REQUEST_TIMEOUT or 30

    def _get_connection(self):
        """Acquire a database connection."""
        return get_connection()

    # =========================================================================
    # QUOTA MANAGEMENT (news_api_usage)
    # =========================================================================

    def get_quota_status(self) -> Dict[str, Any]:
        """
        Check today's API call budget usage.
        Returns quota details including remaining calls and whether calls are permitted.
        """
        today = datetime.now(timezone.utc).date()
        conn = self._get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT calls_used, max_daily_calls, last_request_at
                    FROM news_api_usage
                    WHERE provider_name = 'Marketaux' AND usage_date = %s;
                    """,
                    (today,),
                )
                row = cur.fetchone()
                if row:
                    calls_used, max_daily_calls, last_request_at = row
                else:
                    calls_used = 0
                    max_daily_calls = 100
                    last_request_at = None

                remaining = max(0, max_daily_calls - calls_used)
                return {
                    "provider_name": "Marketaux",
                    "usage_date": str(today),
                    "calls_used": calls_used,
                    "max_daily_calls": max_daily_calls,
                    "remaining_calls": remaining,
                    "can_request": remaining > 0,
                    "last_request_at": last_request_at.isoformat() if last_request_at else None,
                }
        finally:
            conn.close()

    def _increment_quota_usage(self) -> None:
        """Atomically record an API call made today."""
        today = datetime.now(timezone.utc).date()
        conn = self._get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO news_api_usage (provider_name, usage_date, calls_used, max_daily_calls, last_request_at, updated_at)
                    VALUES ('Marketaux', %s, 1, 100, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    ON CONFLICT (provider_name, usage_date)
                    DO UPDATE SET
                        calls_used = news_api_usage.calls_used + 1,
                        last_request_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP;
                    """,
                    (today,),
                )
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Failed to record Marketaux API usage: {e}")
        finally:
            conn.close()

    # =========================================================================
    # CACHE RETRIEVAL & STORAGE (news_articles)
    # =========================================================================

    def _get_cached_articles(self, query_key: str) -> List[Dict[str, Any]]:
        """
        Retrieve valid unexpired cached articles for the specified query key.
        """
        conn = self._get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT raw_payload
                    FROM news_articles
                    WHERE query_key = %s
                      AND expires_at > CURRENT_TIMESTAMP
                    ORDER BY published_at DESC;
                    """,
                    (query_key,),
                )
                rows = cur.fetchall()
                articles = []
                for row in rows:
                    if row[0]:
                        payload = row[0] if isinstance(row[0], dict) else json.loads(row[0])
                        articles.append(payload)
                return articles
        finally:
            conn.close()

    def _save_articles_to_cache(
        self,
        articles: List[Dict[str, Any]],
        query_type: str,
        query_key: str,
    ) -> None:
        """
        Save incoming articles to PostgreSQL news_articles cache with adaptive TTL.
        """
        if not articles:
            return

        ttl_minutes = DEFAULT_TTL_MINUTES.get(query_type, 30)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)

        conn = self._get_connection()
        try:
            with conn.cursor() as cur:
                for article in articles:
                    uuid = article.get("uuid")
                    if not uuid:
                        continue
                    title = article.get("title", "")
                    description = article.get("description", "")
                    snippet = article.get("snippet", "")
                    url = article.get("url", "")
                    source = article.get("source", "")
                    language = article.get("language", "en")

                    # Parse published_at
                    pub_str = article.get("published_at")
                    if pub_str:
                        try:
                            published_at = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                        except Exception:
                            published_at = datetime.now(timezone.utc)
                    else:
                        published_at = datetime.now(timezone.utc)

                    cur.execute(
                        """
                        INSERT INTO news_articles (
                            external_uuid, title, description, snippet, url,
                            source_name, published_at, language, query_type,
                            query_key, raw_payload, expires_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (external_uuid)
                        DO UPDATE SET
                            query_type = EXCLUDED.query_type,
                            query_key = EXCLUDED.query_key,
                            raw_payload = EXCLUDED.raw_payload,
                            expires_at = EXCLUDED.expires_at;
                        """,
                        (
                            uuid,
                            title,
                            description,
                            snippet,
                            url,
                            source,
                            published_at,
                            language,
                            query_type,
                            query_key,
                            json.dumps(article),
                            expires_at,
                        ),
                    )
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Failed to cache articles for query {query_key}: {e}")
        finally:
            conn.close()

    # =========================================================================
    # NETWORK FETCHING WITH BUDGET ENFORCEMENT
    # =========================================================================

    def _fetch_from_api(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Execute HTTP request to Marketaux /news/all endpoint if quota permits.
        """
        if not self.api_key:
            logger.warning("MARKETAUX_API_KEY is not configured.")
            return []

        # Check quota status
        quota = self.get_quota_status()
        if not quota["can_request"]:
            logger.warning(
                f"Marketaux daily call quota reached ({quota['calls_used']}/{quota['max_daily_calls']}). "
                "Returning empty payload to prevent rate limit penalties."
            )
            return []

        endpoint = f"{self.base_url}/news/all"
        req_params = {
            "api_token": self.api_key,
            "limit": 3,  # Free tier returns max 3 articles per request
            "language": "en",
            **params,
        }

        try:
            response = requests.get(endpoint, params=req_params, timeout=self.timeout)
            if response.status_code == 200:
                self._increment_quota_usage()
                payload = response.json()
                data = payload.get("data", [])
                return data
            elif response.status_code == 429:
                logger.warning("Marketaux API returned 429 Too Many Requests.")
                return []
            else:
                logger.error(
                    f"Marketaux API request failed: {response.status_code} - {response.text[:200]}"
                )
                return []
        except Exception as e:
            logger.error(f"Marketaux network request error: {e}")
            return []

    # =========================================================================
    # PUBLIC ACCESS INTERFACES
    # =========================================================================

    def get_company_news(
        self,
        symbol: str,
        force_refresh: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Fetch news for a specific Indian equity symbol (e.g., 'RELIANCE', 'RELIANCE.NS', 'TCS').
        Checks Postgres cache first; queries API only on cache miss or force_refresh.
        """
        # Standardize symbol for query key
        clean_sym = symbol.strip().upper()
        api_sym = clean_sym if clean_sym.endswith(".NS") or clean_sym.endswith(".BO") else f"{clean_sym}.NS"
        query_key = f"COMPANY:{clean_sym.replace('.NS', '').replace('.BO', '')}"

        if not force_refresh:
            cached = self._get_cached_articles(query_key)
            if cached:
                return cached

        # Query Marketaux API
        params = {
            "symbols": api_sym,
            "filter_entities": "true",
        }
        articles = self._fetch_from_api(params)
        if articles:
            self._save_articles_to_cache(articles, query_type="company", query_key=query_key)
            return articles

        # Return whatever we had cached if fresh request returned empty
        return self._get_cached_articles(query_key)

    def get_company_news_as_of(
        self,
        symbol: str,
        as_of_date: date,
        lookback_days: int = 30,
    ) -> List[Dict[str, Any]]:
        """
        Point-in-time read: stored articles for a symbol published in the
        `lookback_days` window ending on `as_of_date`. Never calls the API and
        ignores cache expiry, so historical analyses are reproducible.
        """
        clean_sym = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
        conn = self._get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT raw_payload
                    FROM news_articles
                    WHERE query_key = %s
                      AND (published_at AT TIME ZONE 'Asia/Kolkata')::date <= %s
                      AND (published_at AT TIME ZONE 'Asia/Kolkata')::date > %s
                    ORDER BY published_at DESC;
                    """,
                    (f"COMPANY:{clean_sym}", as_of_date, as_of_date - timedelta(days=lookback_days)),
                )
                return [
                    (r[0] if isinstance(r[0], dict) else json.loads(r[0]))
                    for r in cur.fetchall() if r[0]
                ]
        finally:
            conn.close()

    def get_market_news(self, force_refresh: bool = False) -> List[Dict[str, Any]]:
        """
        Fetch broad Indian market headline news (NIFTY, Indian Equities).
        Checks Postgres cache first.
        """
        query_key = "MARKET:INDIA_GENERAL"

        if not force_refresh:
            cached = self._get_cached_articles(query_key)
            if cached:
                return cached

        params = {
            "countries": "in",
            "search": "NIFTY OR Sensex OR Indian market",
        }
        articles = self._fetch_from_api(params)
        if articles:
            self._save_articles_to_cache(articles, query_type="market", query_key=query_key)
            return articles

        return self._get_cached_articles(query_key)

    def get_topic_news(
        self,
        topic: str,
        query_type: str = "macro",
        force_refresh: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Fetch news for a specific macro or commodity catalyst topic (e.g. 'crude oil', 'rbi', 'fed').
        """
        clean_topic = topic.strip().upper()
        query_key = f"{query_type.upper()}:{clean_topic}"

        if not force_refresh:
            cached = self._get_cached_articles(query_key)
            if cached:
                return cached

        params = {
            "search": topic,
            "countries": "in",
        }
        articles = self._fetch_from_api(params)
        if articles:
            self._save_articles_to_cache(articles, query_type=query_type, query_key=query_key)
            return articles

        return self._get_cached_articles(query_key)
