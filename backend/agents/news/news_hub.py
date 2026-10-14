"""
News hub: ingest, deduplicate, link and score news from every source, and
aggregate company sentiment from everything stored.

Deduplication
- Exact: the same normalised title (publisher suffix and punctuation removed)
  from the same source is stored once (dedupe_key).
- Near-duplicate: for each company, items within two days whose title token
  sets overlap by Jaccard >= 0.6 share a cluster_id. Aggregates count a
  cluster once, so ten outlets repeating one story do not look like ten events.

Entity linking
- query: the item came from a company-specific query (Google News, GDELT, NSE).
- name_match: market-wide feed whose text contains the company's full name.
- symbol_match: market-wide feed with the ticker as an upper-case token.

Sentiment aggregation is point-in-time: only items published on or before
as_of count, weighted by recency (half-life 7 days) and source reliability.
"""

import hashlib
import json
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit, urlunsplit

import numpy as np

from backend.agents.news.lexicon import score_text
from backend.providers.news.sources import (
    NSEClient, RawNewsItem, fetch_gdelt, fetch_google_news, fetch_rss_feeds,
)

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
SOURCE_WEIGHT = {
    "nse_announcement": 1.0, "economic_times": 0.9, "moneycontrol": 0.9, "marketaux": 0.8,
    "google_news": 0.8, "gdelt": 0.6,
}
HALF_LIFE_DAYS = 7.0
LEXICON = "lexicon_v1"

_SUFFIX = re.compile(r"\s+[-|]\s+[^-|]{2,60}$")
_STOP = {"the", "a", "an", "of", "to", "in", "on", "for", "and", "with", "as", "at", "by", "is", "its", "from", "after"}


def normalise_title(title: str) -> str:
    t = _SUFFIX.sub("", title.strip())
    t = re.sub(r"[^a-z0-9 ]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def dedupe_key(title: str) -> str:
    return hashlib.sha1(normalise_title(title).encode()).hexdigest()


def canonical_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc.lower(), p.path.rstrip("/"), "", ""))


def title_tokens(title: str) -> set:
    return {w for w in normalise_title(title).split() if w not in _STOP and len(w) > 2}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


@dataclass
class CompanyRef:
    company_id: int
    symbol: str
    name: str


def _short_name(name: str) -> str:
    return re.sub(r"\s+(ltd|limited)\.?$", "", name.strip(), flags=re.I).strip()


class NewsHub:
    def __init__(self, connection):
        self.conn = connection
        self._companies: Optional[List[CompanyRef]] = None
        self._nse: Optional[NSEClient] = None

    # -- reference data ---------------------------------------------------

    def companies(self) -> List[CompanyRef]:
        if self._companies is None:
            cur = self.conn.cursor()
            cur.execute("SELECT company_id, symbol, company_name FROM companies")
            self._companies = [CompanyRef(*r) for r in cur.fetchall()]
            cur.close()
        return self._companies

    def company(self, symbol: str) -> Optional[CompanyRef]:
        s = symbol.upper()
        return next((c for c in self.companies() if c.symbol.upper() == s), None)

    def link_by_text(self, text: str) -> List[Tuple[int, str, float]]:
        out = []
        low = f" {text.lower()} "
        for c in self.companies():
            nm = _short_name(c.name).lower()
            if len(nm) >= 6 and re.search(r"(?<![a-z])" + re.escape(nm) + r"(?![a-z])", low):
                out.append((c.company_id, "name_match", 0.9))
            elif len(c.symbol) >= 3 and re.search(r"(?<![A-Za-z])" + re.escape(c.symbol.upper()) + r"(?![A-Za-z])", text):
                out.append((c.company_id, "symbol_match", 0.6))
        return out

    # -- storage ------------------------------------------------------------

    def store(self, items: Iterable[RawNewsItem], link_to: Optional[CompanyRef] = None) -> Tuple[int, int]:
        """Insert new items, link companies, score sentiment, assign clusters. Returns (seen, new)."""
        cur = self.conn.cursor()
        seen = new = 0
        try:
            for it in items:
                seen += 1
                # Exchange filings often share a subject line ("Updates"), so they
                # are identified by their exchange sequence id, not their title.
                if it.source == "nse_announcement" and it.source_item_id:
                    key = hashlib.sha1(f"nse:{it.source_item_id}".encode()).hexdigest()
                else:
                    key = dedupe_key(it.title)
                cur.execute(
                    """
                    INSERT INTO news_items (source, source_item_id, url, url_canonical, title, summary, publisher,
                                            language, published_at, dedupe_key, category, raw)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (source, dedupe_key) DO NOTHING
                    RETURNING news_id
                    """,
                    (it.source, (it.source_item_id or None) and it.source_item_id[:200], it.url,
                     canonical_url(it.url), it.title[:2000], (it.summary or None) and it.summary[:4000],
                     (it.publisher or None) and it.publisher[:200], (it.language or None) and it.language[:20],
                     it.published_at, key, (it.category or None) and it.category[:120],
                     json.dumps(it.raw) if it.raw else None),
                )
                row = cur.fetchone()
                if row is None:
                    cur.execute("SELECT news_id FROM news_items WHERE source = %s AND dedupe_key = %s", (it.source, key))
                    news_id = cur.fetchone()[0]
                else:
                    news_id = row[0]
                    new += 1
                    sc = score_text(it.title, it.summary, it.category)
                    cur.execute(
                        """INSERT INTO news_item_scores (news_id, method, sentiment, label, event_type, rationale)
                           VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                        (news_id, LEXICON, sc.sentiment, sc.label, sc.event_type, sc.rationale),
                    )
                links = []
                if link_to is not None:
                    links.append((link_to.company_id, "query" if it.source != "nse_announcement" else "nse_symbol", 1.0))
                elif row is not None:
                    links.extend(self.link_by_text(f"{it.title} {it.summary or ''}"))
                for cid, method, conf in links:
                    cur.execute(
                        """INSERT INTO news_item_companies (news_id, company_id, match_method, confidence)
                           VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                        (news_id, cid, method, conf),
                    )
                    self._assign_cluster(cur, news_id, cid, it)
                if not links:
                    self._assign_cluster(cur, news_id, None, it)
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        finally:
            cur.close()
        return seen, new

    def _assign_cluster(self, cur, news_id: int, company_id: Optional[int], it: RawNewsItem):
        cur.execute("SELECT cluster_id FROM news_items WHERE news_id = %s", (news_id,))
        if cur.fetchone()[0] is not None:
            return
        if it.source == "nse_announcement":
            # Each exchange filing is its own story
            cur.execute("UPDATE news_items SET cluster_id = %s WHERE news_id = %s", (news_id, news_id))
            return
        lo, hi = it.published_at - timedelta(days=2), it.published_at + timedelta(days=2)
        if company_id is not None:
            cur.execute(
                """SELECT n.news_id, n.title, COALESCE(n.cluster_id, n.news_id) FROM news_items n
                   JOIN news_item_companies l ON l.news_id = n.news_id
                   WHERE l.company_id = %s AND n.news_id <> %s AND n.published_at BETWEEN %s AND %s""",
                (company_id, news_id, lo, hi),
            )
        else:
            cur.execute(
                """SELECT news_id, title, COALESCE(cluster_id, news_id) FROM news_items
                   WHERE news_id <> %s AND dedupe_key = %s""",
                (news_id, dedupe_key(it.title)),
            )
        toks = title_tokens(it.title)
        cluster = news_id
        for other_id, other_title, other_cluster in cur.fetchall():
            if dedupe_key(other_title) == dedupe_key(it.title) or jaccard(toks, title_tokens(other_title)) >= 0.6:
                cluster = other_cluster
                break
        cur.execute("UPDATE news_items SET cluster_id = %s WHERE news_id = %s", (cluster, news_id))

    def _log(self, source: str, query: Optional[str], status: str, seen=0, new=0, error=None):
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO news_fetch_log (source, query, status, items_seen, items_new, error) VALUES (%s,%s,%s,%s,%s,%s)",
            (source, query, status, seen, new, (error or "")[:500] or None),
        )
        self.conn.commit()
        cur.close()

    # -- refresh ------------------------------------------------------------

    def refresh_company(self, symbol: str, sources: Optional[List[str]] = None, days: int = 30) -> Dict[str, Dict]:
        """Fetch company-specific news from Google News, NSE and GDELT."""
        c = self.company(symbol)
        if c is None:
            raise ValueError(f"Unknown symbol {symbol}")
        sources = sources or ["google_news", "nse_announcement", "gdelt"]
        result = {}
        for src in sources:
            try:
                if src == "google_news":
                    items = fetch_google_news(c.name, c.symbol, days=days)
                elif src == "nse_announcement":
                    self._nse = self._nse or NSEClient()
                    end = date.today()
                    items = self._nse.announcements(c.symbol, end - timedelta(days=days), end)
                elif src == "gdelt":
                    end = datetime.now(timezone.utc)
                    items = fetch_gdelt(c.name, c.symbol, end - timedelta(days=days), end)
                else:
                    continue
                seen, new = self.store(items, link_to=c)
                self._log(src, c.symbol, "ok", seen, new)
                result[src] = {"seen": seen, "new": new}
            except Exception as ex:
                logger.warning("News refresh %s/%s failed: %s", src, c.symbol, ex)
                self.conn.rollback()
                self._log(src, c.symbol, "error", error=str(ex))
                result[src] = {"error": str(ex)}
        return result

    def refresh_market_feeds(self) -> Dict[str, Dict]:
        """Economic Times and Moneycontrol feeds, linked to companies by name."""
        out = {}
        for src in ("economic_times", "moneycontrol"):
            try:
                seen, new = self.store(fetch_rss_feeds(src))
                self._log(src, None, "ok", seen, new)
                out[src] = {"seen": seen, "new": new}
            except Exception as ex:
                self.conn.rollback()
                self._log(src, None, "error", error=str(ex))
                out[src] = {"error": str(ex)}
        return out

    def backfill_nse(self, symbol: str, start: date, end: date, chunk_days: int = 365) -> int:
        c = self.company(symbol)
        if c is None:
            return 0
        self._nse = self._nse or NSEClient()
        total = 0
        failed = 0
        s = start
        while s <= end:
            e = min(s + timedelta(days=chunk_days - 1), end)
            try:
                _, new = self.store(self._nse.announcements(c.symbol, s, e), link_to=c)
                total += new
            except Exception as ex:
                logger.warning("NSE backfill %s %s-%s failed: %s", symbol, s, e, ex)
                self.conn.rollback()
                failed += 1
            s = e + timedelta(days=1)
        # Only a fully successful backfill is marked ok, so a resumed run retries failures
        self._log("nse_announcement", f"backfill:{symbol}", "ok" if not failed else "error", new=total,
                  error=None if not failed else f"{failed} chunk(s) failed")
        return total

    def import_marketaux(self) -> int:
        """Bring cached Marketaux articles into the unified store."""
        cur = self.conn.cursor()
        cur.execute("SELECT title, description, url, source_name, published_at, query_key, external_uuid FROM news_articles")
        rows = cur.fetchall()
        cur.close()
        n = 0
        for title, desc, url, src_name, pub, qkey, uuid in rows:
            item = RawNewsItem(source="marketaux", title=title, summary=desc, url=url, publisher=src_name,
                               published_at=pub, source_item_id=uuid)
            link = self.company(qkey.split(":", 1)[1]) if qkey and qkey.startswith("COMPANY:") else None
            _, new = self.store([item], link_to=link)
            n += new
        return n

    # -- aggregation -----------------------------------------------------------

    def company_items(self, company_id: int, as_of: Optional[date] = None, days: int = 30) -> List[Dict]:
        as_of = as_of or date.today()
        end = datetime.combine(as_of, datetime.max.time(), tzinfo=IST)
        start = end - timedelta(days=days)
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT n.news_id, n.source, n.title, n.url, n.publisher, n.published_at, COALESCE(n.cluster_id, n.news_id),
                   s.sentiment, s.label, s.event_type, s.rationale, l.match_method, l.confidence, n.category
            FROM news_items n
            JOIN news_item_companies l ON l.news_id = n.news_id
            LEFT JOIN news_item_scores s ON s.news_id = n.news_id AND s.method = %s
            WHERE l.company_id = %s AND n.published_at BETWEEN %s AND %s
            ORDER BY n.published_at DESC
            """,
            (LEXICON, company_id, start, end),
        )
        cols = ["news_id", "source", "title", "url", "publisher", "published_at", "cluster_id", "sentiment",
                "label", "event_type", "rationale", "match_method", "confidence", "category"]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        cur.close()
        return rows

    def company_sentiment(self, company_id: int, as_of: Optional[date] = None, days: int = 30) -> Dict:
        """
        Recency- and source-weighted sentiment over every stored item, one vote
        per story cluster. Returns score in [-1, 1] plus the items it used.
        """
        as_of = as_of or date.today()
        items = self.company_items(company_id, as_of, days)
        ref = datetime.combine(as_of, datetime.max.time(), tzinfo=IST)
        clusters: Dict[int, List[Dict]] = {}
        for it in items:
            clusters.setdefault(it["cluster_id"], []).append(it)
        num = den = 0.0
        votes = []
        for cid, group in clusters.items():
            lead = max(group, key=lambda g: SOURCE_WEIGHT.get(g["source"], 0.5))
            age = max((ref - min(g["published_at"] for g in group)).total_seconds() / 86400, 0)
            w = SOURCE_WEIGHT.get(lead["source"], 0.5) * float(lead["confidence"] or 1) * 0.5 ** (age / HALF_LIFE_DAYS)
            s = float(np.mean([float(g["sentiment"] or 0) for g in group]))
            num += w * s
            den += w
            votes.append({
                "cluster_id": cid, "news_id": lead["news_id"], "title": lead["title"], "url": lead["url"],
                "source": lead["source"], "sources": sorted({g["source"] for g in group}), "duplicates": len(group),
                "published_at": min(g["published_at"] for g in group).isoformat(), "sentiment": round(s, 3),
                "event_type": lead["event_type"], "weight": round(w, 3), "rationale": lead["rationale"],
            })
        votes.sort(key=lambda v: -v["weight"] * abs(v["sentiment"]))
        by_source: Dict[str, int] = {}
        for it in items:
            by_source[it["source"]] = by_source.get(it["source"], 0) + 1
        by_event: Dict[str, int] = {}
        for v in votes:
            by_event[v["event_type"] or "general"] = by_event.get(v["event_type"] or "general", 0) + 1
        score = num / den if den else 0.0
        return {
            "as_of": str(as_of),
            "window_days": days,
            "score": round(score, 4),
            "label": "positive" if score > 0.15 else "negative" if score < -0.15 else "neutral",
            "items": len(items),
            "stories": len(clusters),
            "by_source": by_source,
            "by_event_type": by_event,
            "top_stories": votes[:10],
            "method": f"{LEXICON}; recency half-life {HALF_LIFE_DAYS:g}d; one vote per story cluster; source weights {SOURCE_WEIGHT}",
        }
