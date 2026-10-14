"""
Free news sources.

- Google News RSS search (per company query, last ~100 items)
- Economic Times and Moneycontrol RSS feeds (market-wide; entity-linked later)
- NSE corporate announcements API (per symbol, with date ranges for history)
- GDELT DOC 2.0 API (per company query, history back to 2017; 1 request / 5 s)

Every fetcher returns RawNewsItem objects; storage, deduplication and entity
linking live in backend.agents.news.news_hub. Responses are treated as
untrusted data: XML is parsed without entity resolution or network access.
"""

import email.utils
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional
from urllib.parse import quote_plus

import requests
from lxml import etree

logger = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
_XML_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False, recover=True)

RSS_FEEDS: Dict[str, Dict[str, str]] = {
    "economic_times": {
        "markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "stocks": "https://economictimes.indiatimes.com/markets/stocks/news/rssfeeds/2146842.cms",
        "earnings": "https://economictimes.indiatimes.com/markets/stocks/earnings/rssfeeds/54953131.cms",
        "industry": "https://economictimes.indiatimes.com/industry/rssfeeds/13352306.cms",
    },
    "moneycontrol": {
        "business": "https://www.moneycontrol.com/rss/business.xml",
        "market_reports": "https://www.moneycontrol.com/rss/marketreports.xml",
        "latest": "https://www.moneycontrol.com/rss/latestnews.xml",
        "results": "https://www.moneycontrol.com/rss/results.xml",
    },
}


@dataclass
class RawNewsItem:
    source: str
    title: str
    published_at: datetime
    url: Optional[str] = None
    summary: Optional[str] = None
    publisher: Optional[str] = None
    language: Optional[str] = "en"
    source_item_id: Optional[str] = None
    category: Optional[str] = None
    symbol_hint: Optional[str] = None  # company the query was about, if any
    raw: Dict = field(default_factory=dict)


def _strip_html(s: Optional[str]) -> Optional[str]:
    if not s:
        return s
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _parse_rfc822(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(s.strip())
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _get(url: str, timeout: int = 20, **kw) -> requests.Response:
    return requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT}, **kw)


def parse_rss(xml_bytes: bytes, source: str, symbol_hint: Optional[str] = None, category: Optional[str] = None) -> List[RawNewsItem]:
    root = etree.fromstring(xml_bytes, parser=_XML_PARSER)
    if root is None:
        return []
    items = []
    for it in root.iter("item"):
        title = _strip_html(it.findtext("title"))
        pub = _parse_rfc822(it.findtext("pubDate"))
        if not title or not pub:
            continue
        src_el = it.find("source")
        publisher = src_el.text.strip() if src_el is not None and src_el.text else None
        items.append(RawNewsItem(
            source=source, title=title, published_at=pub, url=(it.findtext("link") or "").strip() or None,
            summary=_strip_html(it.findtext("description")), publisher=publisher,
            source_item_id=(it.findtext("guid") or "").strip() or None, category=category, symbol_hint=symbol_hint,
        ))
    return items


# ---------------------------------------------------------------------------
# Google News
# ---------------------------------------------------------------------------

def google_news_query(company_name: str, symbol: str) -> str:
    name = re.sub(r"\b(ltd|limited|ltd\.)\b\.?", "", company_name, flags=re.I).strip()
    return f'"{name}" OR "{symbol} share" OR "{symbol} stock"'


def fetch_google_news(company_name: str, symbol: str, days: int = 30) -> List[RawNewsItem]:
    q = google_news_query(company_name, symbol) + f" when:{days}d"
    url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=en-IN&gl=IN&ceid=IN:en"
    r = _get(url)
    r.raise_for_status()
    items = parse_rss(r.content, "google_news", symbol_hint=symbol)
    for it in items:
        # Google titles end with " - Publisher"; keep the publisher separately
        if it.publisher and it.title.endswith(f" - {it.publisher}"):
            it.title = it.title[: -len(it.publisher) - 3].strip()
        it.summary = None  # Google's description just repeats the title as HTML
    return items


# ---------------------------------------------------------------------------
# Economic Times / Moneycontrol RSS
# ---------------------------------------------------------------------------

def fetch_rss_feeds(source: str) -> List[RawNewsItem]:
    out: List[RawNewsItem] = []
    for cat, url in RSS_FEEDS[source].items():
        try:
            r = _get(url)
            r.raise_for_status()
            out.extend(parse_rss(r.content, source, category=cat))
        except Exception as ex:
            logger.warning("RSS %s/%s failed: %s", source, cat, ex)
    return out


# ---------------------------------------------------------------------------
# NSE corporate announcements
# ---------------------------------------------------------------------------

class NSEClient:
    """Session-based client: NSE's API needs cookies from its home page."""

    BASE = "https://www.nseindia.com"

    def __init__(self):
        from curl_cffi import requests as cffi_requests

        self._session = cffi_requests.Session(impersonate="chrome")
        self._primed = 0.0
        self._lock = threading.Lock()

    def _prime(self):
        if time.time() - self._primed > 300:
            self._session.get(self.BASE + "/", timeout=20)
            self._primed = time.time()

    def announcements(self, symbol: str, from_date: Optional[date] = None, to_date: Optional[date] = None) -> List[RawNewsItem]:
        with self._lock:
            self._prime()
            url = f"{self.BASE}/api/corporate-announcements?index=equities&symbol={quote_plus(symbol)}"
            if from_date and to_date:
                url += f"&from_date={from_date:%d-%m-%Y}&to_date={to_date:%d-%m-%Y}"
            r = self._session.get(url, timeout=30, headers={
                "Referer": self.BASE + "/companies-listing/corporate-filings-announcements",
                "Accept": "application/json",
            })
            time.sleep(1.0)  # be polite
        if r.status_code != 200:
            raise RuntimeError(f"NSE announcements HTTP {r.status_code}")
        data = r.json()
        rows = data if isinstance(data, list) else data.get("data", [])
        out = []
        for a in rows:
            ts = a.get("an_dt") or a.get("exchdisstime")
            try:
                pub = datetime.strptime(ts, "%d-%b-%Y %H:%M:%S").replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))
            except Exception:
                continue
            subject = (a.get("desc") or "").strip()
            text = _strip_html(a.get("attchmntText") or "") or subject
            out.append(RawNewsItem(
                source="nse_announcement",
                title=f"{a.get('sm_name') or symbol}: {subject}" if subject else text[:200],
                summary=text,
                published_at=pub,
                url=a.get("attchmntFile"),
                publisher="NSE",
                source_item_id=str(a.get("seq_id") or ""),
                category=subject or None,
                symbol_hint=a.get("symbol") or symbol,
                raw={k: a.get(k) for k in ("desc", "attchmntText", "seq_id", "sm_isin", "smIndustry")},
            ))
        return out


# ---------------------------------------------------------------------------
# GDELT
# ---------------------------------------------------------------------------

_GDELT_LOCK = threading.Lock()
_GDELT_LAST = [0.0]


def fetch_gdelt(company_name: str, symbol: str, start: datetime, end: datetime, max_records: int = 250) -> List[RawNewsItem]:
    name = re.sub(r"\b(ltd|limited)\b\.?", "", company_name, flags=re.I).strip()
    query = f'"{name}" sourcecountry:india sourcelang:english'
    url = (
        "https://api.gdeltproject.org/api/v2/doc/doc?mode=artlist&format=json&sort=datedesc"
        f"&maxrecords={max_records}&query={quote_plus(query)}"
        f"&startdatetime={start:%Y%m%d%H%M%S}&enddatetime={end:%Y%m%d%H%M%S}"
    )
    for attempt in range(3):
        with _GDELT_LOCK:
            wait = 5.5 - (time.time() - _GDELT_LAST[0])
            if wait > 0:
                time.sleep(wait)
            r = _get(url, timeout=40)
            _GDELT_LAST[0] = time.time()
        if r.status_code != 429:
            break
        time.sleep(10 * (attempt + 1))
    if r.status_code == 429:
        raise RuntimeError("GDELT rate limited")
    r.raise_for_status()
    try:
        arts = r.json().get("articles", [])
    except ValueError:
        return []  # GDELT returns an empty body when nothing matches
    out = []
    for a in arts:
        try:
            pub = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except Exception:
            continue
        out.append(RawNewsItem(
            source="gdelt", title=_strip_html(a.get("title")) or "", published_at=pub, url=a.get("url"),
            publisher=a.get("domain"), language=(a.get("language") or "").lower()[:20] or None, symbol_hint=symbol,
        ))
    return [o for o in out if o.title]
