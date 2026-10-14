#!/usr/bin/env python3
"""
Refresh the multi-source news store.

  .venv/bin/python scripts/refresh_news.py feeds                 # ET + Moneycontrol RSS
  .venv/bin/python scripts/refresh_news.py company TCS INFY      # Google News, NSE, GDELT for symbols
  .venv/bin/python scripts/refresh_news.py universe [--days 30]  # every company (slow: GDELT is 1 req / 5 s)
  .venv/bin/python scripts/refresh_news.py nse-backfill [--years 2] [SYMBOL ...]
  .venv/bin/python scripts/refresh_news.py marketaux             # import cached Marketaux articles

The NSE backfill is resumable: symbols already backfilled for the same span are skipped.
"""

import argparse
import logging
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.database.connection import get_connection
from backend.agents.news.news_hub import NewsHub


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["feeds", "company", "universe", "nse-backfill", "marketaux"])
    ap.add_argument("symbols", nargs="*")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--years", type=float, default=2.0)
    ap.add_argument("--sources", default="google_news,nse_announcement,gdelt")
    args = ap.parse_intermixed_args()
    logging.basicConfig(level=logging.WARNING)

    conn = get_connection()
    hub = NewsHub(conn)
    try:
        if args.mode == "feeds":
            print(hub.refresh_market_feeds())
        elif args.mode == "marketaux":
            print(f"Imported {hub.import_marketaux()} Marketaux articles")
        elif args.mode in ("company", "universe"):
            syms = args.symbols if args.mode == "company" else sorted(c.symbol for c in hub.companies())
            for i, s in enumerate(syms, 1):
                print(f"[{i}/{len(syms)}] {s}: {hub.refresh_company(s, sources=args.sources.split(','), days=args.days)}", flush=True)
        elif args.mode == "nse-backfill":
            end = date.today()
            start = end - timedelta(days=int(365 * args.years))
            tag = f"{start}:{end}"
            cur = conn.cursor()
            cur.execute("SELECT query FROM news_fetch_log WHERE source = 'nse_announcement' AND query LIKE 'backfill:%%' AND status = 'ok' AND error = %s", (tag,))
            done = {r[0].split(":", 1)[1] for r in cur.fetchall()}
            cur.close()
            syms = args.symbols or sorted(c.symbol for c in hub.companies())
            for i, s in enumerate(syms, 1):
                if s in done:
                    continue
                n = hub.backfill_nse(s, start, end)
                cur = conn.cursor()
                cur.execute("UPDATE news_fetch_log SET error = %s WHERE fetch_id = (SELECT MAX(fetch_id) FROM news_fetch_log WHERE query = %s)", (tag, f"backfill:{s}"))
                conn.commit()
                cur.close()
                print(f"[{i}/{len(syms)}] {s}: {n} new announcements", flush=True)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
