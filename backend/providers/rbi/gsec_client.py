"""
RBI Official Benchmark 10-Year G-Sec Yield Client

Fetches, validates, normalizes, and stores historical Indian Government Security (G-Sec)
par yield benchmark data directly from official Reserve Bank of India (RBI) endpoints:
1. RBI National Summary Data Page (NSDP) for latest active benchmark observations.
2. RBI Weekly Statistical Supplement (WSS) Section 4 for multi-year historical time series.
"""

import logging
import re
import time
import urllib.request
import urllib.error
from datetime import date, datetime
from decimal import Decimal
from typing import List, Dict, Any, Optional, Tuple

from bs4 import BeautifulSoup

from backend.database.connection import get_connection

logger = logging.getLogger(__name__)
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12
}


class RBIGSecClient:
    """Official RBI Benchmark 10-Year G-Sec Yield Client."""

    BASE_URL = "https://www.rbi.org.in"
    NSDP_URL = "https://www.rbi.org.in/Scripts/BS_NSDPDisplay.aspx?param=4"
    WSS_INDEX_URL = "https://www.rbi.org.in/Scripts/WSSViewDetail.aspx?TYPE=Section&PARAM1=4"
    WSS_VIEW_URL = "https://www.rbi.org.in/Scripts/WSSView.aspx?Id="

    DEFAULT_HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    def __init__(self, timeout: int = 20, max_retries: int = 3):
        self.timeout = timeout
        self.max_retries = max_retries
        self._provider_id: Optional[int] = None

    def _http_get(self, url: str) -> str:
        """Fetch URL content with retry backoff."""
        last_error = None
        for attempt in range(1, self.max_retries + 1):
            try:
                req = urllib.request.Request(url, headers=self.DEFAULT_HEADERS)
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return resp.read().decode("utf-8", errors="ignore")
            except Exception as e:
                last_error = e
                logger.warning("Attempt %d failed fetching %s: %s", attempt, url, e)
                if attempt < self.max_retries:
                    time.sleep(1.0 * attempt)
        raise RuntimeError(f"Failed to fetch {url} after {self.max_retries} attempts: {last_error}")

    def get_provider_id(self, conn=None) -> int:
        """Get or cache RBI provider_id from data_providers table."""
        if self._provider_id is not None:
            return self._provider_id

        should_close = False
        if conn is None:
            conn = get_connection()
            should_close = True

        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT provider_id FROM data_providers WHERE provider_name = 'Reserve Bank of India';"
                )
                row = cur.fetchone()
                if row:
                    self._provider_id = row[0]
                else:
                    cur.execute(
                        """
                        INSERT INTO data_providers (provider_name, provider_type, website, description)
                        VALUES ('Reserve Bank of India', 'Central Bank', 'https://www.rbi.org.in',
                                'Official central bank and monetary authority of India.')
                        RETURNING provider_id;
                        """
                    )
                    self._provider_id = cur.fetchone()[0]
                    conn.commit()
            return self._provider_id
        finally:
            if should_close:
                conn.close()

    def _parse_table_dates_and_yields(self, html: str, source_label: str) -> List[Dict[str, Any]]:
        """
        Parses RBI table HTML containing 10-Year G-Sec Par Yield observations.
        Handles multi-column headers with year spans and weekly date headers,
        supporting variations where year headers appear either inside or immediately
        above the Item/Week Ended row.
        """
        soup = BeautifulSoup(html, "html.parser")
        results: List[Dict[str, Any]] = []

        for table in soup.find_all("table"):
            table_text = table.get_text()
            if "10-Year G-Sec" not in table_text:
                continue

            rows = table.find_all("tr")
            for i, r in enumerate(rows):
                if r.find("table"):
                    continue  # Skip nested wrapper rows

                r_text = r.get_text()
                if "Item/Week Ended" not in r_text and "Week Ended" not in r_text:
                    continue

                # 1. Parse years: check row i first, or row i-1 if years are in row above
                expanded_years: List[str] = []
                for yc in r.find_all(["td", "th"]):
                    m_year = re.search(r"(19\d\d|20\d\d)", yc.get_text(strip=True))
                    if m_year:
                        colspan = int(yc.get("colspan", 1))
                        expanded_years.extend([m_year.group(1)] * colspan)

                if not expanded_years and i > 0:
                    prev_r = rows[i - 1]
                    for yc in prev_r.find_all(["td", "th"]):
                        m_year = re.search(r"(19\d\d|20\d\d)", yc.get_text(strip=True))
                        if m_year:
                            colspan = int(yc.get("colspan", 1))
                            expanded_years.extend([m_year.group(1)] * colspan)

                # 2. Extract date strings: can be in row i or row i+1
                date_strings: List[str] = []
                cells_i = [c.get_text(strip=True) for c in r.find_all(["td", "th"]) if c.get_text(strip=True)]
                month_cells = [c for c in cells_i if any(m in c.lower() for m in MONTH_MAP.keys())]
                if len(month_cells) >= 3:
                    date_strings = month_cells
                elif i + 1 < len(rows):
                    cells_next = [c.get_text(strip=True) for c in rows[i + 1].find_all(["td", "th"]) if c.get_text(strip=True)]
                    month_cells_next = [c for c in cells_next if any(m in c.lower() for m in MONTH_MAP.keys())]
                    if len(month_cells_next) >= 3:
                        date_strings = month_cells_next

                # 3. Find 10-Year G-Sec yield row
                yield_row = None
                for yr in rows[i:]:
                    if yr.find("table"):
                        continue
                    if "10-Year G-Sec" in yr.get_text():
                        yield_row = yr
                        break

                if not yield_row or not expanded_years or not date_strings:
                    continue

                yield_cells = [yc.get_text(strip=True) for yc in yield_row.find_all(["td", "th"])]
                raw_yields = [y for y in yield_cells if re.match(r"^\d+\.\d+$", y)]

                # 4. Align year + date + yield
                for y_str, d_str, val_str in zip(expanded_years, date_strings, raw_yields):
                    parsed_date = self._parse_observation_date(y_str, d_str)
                    parsed_yield = self._parse_yield_value(val_str)

                    if parsed_date and parsed_yield is not None:
                        results.append({
                            "yield_date": parsed_date,
                            "instrument": "GSEC",
                            "tenor": "10Y",
                            "yield_percent": parsed_yield,
                            "source": source_label,
                        })

                if results:
                    return results

        return results

    def _parse_observation_date(self, year_str: str, date_str: str) -> Optional[date]:
        """Parses strings like year='2026', date='Sep. 25' or 'Sep 25' into a date object."""
        try:
            clean_str = re.sub(r"[^A-Za-z0-9\s]", "", date_str).strip()
            parts = clean_str.split()
            if len(parts) >= 2:
                month_prefix = parts[0][:3].lower()
                month_num = MONTH_MAP.get(month_prefix)
                day_num = int(parts[1])
                year_num = int(year_str)
                if month_num and 1 <= day_num <= 31 and 1990 <= year_num <= 2050:
                    return date(year_num, month_num, day_num)
        except Exception as e:
            logger.debug("Failed to parse date (%s, %s): %s", year_str, date_str, e)
        return None

    def _parse_yield_value(self, val_str: str) -> Optional[float]:
        """Validates and parses yield value ensuring it is within realistic bounds (2.0% - 15.0%)."""
        try:
            # Clean non-numeric characters except decimal
            clean_val = re.sub(r"[^\d\.]", "", val_str)
            if not clean_val:
                return None
            val = float(clean_val)
            # Benchmark Indian 10Y G-Sec historical range is ~4.5% to 14.5%
            if 2.0 <= val <= 16.0:
                return round(val, 4)
            else:
                logger.warning("Yield %f out of expected bounds (2.0 - 16.0), rejecting.", val)
                return None
        except Exception:
            return None

    def fetch_live_rates(self) -> List[Dict[str, Any]]:
        """Fetches the latest benchmark observations from RBI NSDP endpoint."""
        logger.info("Fetching latest benchmark yields from RBI NSDP: %s", self.NSDP_URL)
        html = self._http_get(self.NSDP_URL)
        rates = self._parse_table_dates_and_yields(html, source_label="RBI_NSDP")
        logger.info("Parsed %d observations from RBI NSDP.", len(rates))
        return rates

    def fetch_bulletin_index(self) -> List[Dict[str, str]]:
        """Fetches the index of all published WSS Interest Rate bulletins."""
        logger.info("Fetching WSS bulletin index from: %s", self.WSS_INDEX_URL)
        html = self._http_get(self.WSS_INDEX_URL)
        soup = BeautifulSoup(html, "html.parser")
        table = soup.find("table", {"class": "tablebg"}) or soup.find("table")
        if not table:
            return []

        bulletins: List[Dict[str, str]] = []
        curr_date = None
        for r in table.find_all("tr"):
            cells = [c.get_text(strip=True) for c in r.find_all(["td", "th"])]
            if len(cells) == 1 and re.search(r"\d{2}\s+[A-Za-z]{3}\s+\d{4}", cells[0]):
                curr_date = cells[0]
            elif r.find("a") and curr_date:
                link = r.find("a")
                m = re.search(r"Id=(\d+)", link.get("href", ""))
                if m:
                    bulletins.append({
                        "publication_date": curr_date,
                        "bulletin_id": m.group(1),
                        "url": f"{self.BASE_URL}/Scripts/{link['href']}",
                    })
        logger.info("Found %d total WSS weekly bulletins in index.", len(bulletins))
        return bulletins

    def fetch_bulletin(self, bulletin_id: str) -> List[Dict[str, Any]]:
        """Fetches and parses a single WSS weekly bulletin."""
        url = f"{self.WSS_VIEW_URL}{bulletin_id}"
        html = self._http_get(url)
        return self._parse_table_dates_and_yields(html, source_label="RBI_WSS")

    def fetch_historical_series(self, years: int = 5, step: int = 4) -> List[Dict[str, Any]]:
        """
        Backfills historical weekly 10-Year G-Sec par yields.
        Since each weekly bulletin contains 5 consecutive weeks of data,
        sampling every 4th bulletin provides seamless continuous coverage without missing weeks.
        """
        logger.info("Backfilling %d years of 10Y G-Sec yields from RBI WSS (step=%d)...", years, step)
        index = self.fetch_bulletin_index()
        if not index:
            logger.warning("No bulletins found in index, falling back to NSDP.")
            return self.fetch_live_rates()

        # ~52 bulletins per year
        target_count = min(len(index), years * 52)
        target_bulletins = index[:target_count]

        # Sample every `step` bulletins to achieve full coverage efficiently
        sampled_indices = list(range(0, len(target_bulletins), step))
        # Ensure the earliest one in the target range is included
        if (len(target_bulletins) - 1) not in sampled_indices:
            sampled_indices.append(len(target_bulletins) - 1)

        all_observations: Dict[date, Dict[str, Any]] = {}
        total_fetches = len(sampled_indices)
        logger.info("Sampling %d bulletins to cover %d weeks (~%d years)...", total_fetches, target_count, years)

        for i, idx in enumerate(sampled_indices, 1):
            bulletin = target_bulletins[idx]
            b_id = bulletin["bulletin_id"]
            try:
                rates = self.fetch_bulletin(b_id)
                for r in rates:
                    d = r["yield_date"]
                    # Retain observation (or update with WSS source)
                    all_observations[d] = r
                if i % 10 == 0 or i == total_fetches:
                    logger.info("Progress: %d/%d bulletins fetched (%d unique observations so far)...",
                                i, total_fetches, len(all_observations))
                # Slight polite throttling between requests
                time.sleep(0.3)
            except Exception as e:
                logger.warning("Failed to fetch bulletin %s (%s): %s", b_id, bulletin["publication_date"], e)

        sorted_rates = sorted(all_observations.values(), key=lambda x: x["yield_date"])
        logger.info("Backfill complete. Total unique observations gathered: %d", len(sorted_rates))
        return sorted_rates

    def save_to_database(self, observations: List[Dict[str, Any]], conn=None) -> Tuple[int, int]:
        """
        Inserts observations into risk_free_rates table idempotently.
        Returns (inserted_or_updated_count, skipped_count).
        """
        if not observations:
            return 0, 0

        should_close = False
        if conn is None:
            conn = get_connection()
            should_close = True

        provider_id = self.get_provider_id(conn)
        count = 0

        try:
            with conn.cursor() as cur:
                insert_sql = """
                    INSERT INTO risk_free_rates (
                        yield_date, instrument, tenor, yield_percent, provider_id, source, retrieved_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                    ON CONFLICT (instrument, tenor, yield_date)
                    DO UPDATE SET
                        yield_percent = EXCLUDED.yield_percent,
                        source = EXCLUDED.source,
                        retrieved_at = EXCLUDED.retrieved_at;
                """
                for obs in observations:
                    cur.execute(
                        insert_sql,
                        (
                            obs["yield_date"],
                            obs.get("instrument", "GSEC"),
                            obs.get("tenor", "10Y"),
                            obs["yield_percent"],
                            provider_id,
                            obs.get("source", "RBI_WSS"),
                        ),
                    )
                    count += 1
                conn.commit()
            return count, 0
        finally:
            if should_close:
                conn.close()

    def get_rate_for_date(self, as_of_date: date, tenor: str = "10Y", conn=None) -> Optional[Decimal]:
        """
        Retrieves the effective risk-free rate for a given date using forward-fill:
        Returns the latest published benchmark rate observed on or before as_of_date.
        """
        should_close = False
        if conn is None:
            conn = get_connection()
            should_close = True

        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT yield_percent
                    FROM risk_free_rates
                    WHERE instrument = 'GSEC'
                      AND tenor = %s
                      AND yield_date <= %s
                    ORDER BY yield_date DESC
                    LIMIT 1;
                    """,
                    (tenor, as_of_date),
                )
                row = cur.fetchone()
                return Decimal(str(row[0])) if row else None
        finally:
            if should_close:
                conn.close()
