#!/usr/bin/env python3
"""
Compute abnormal returns around every stored news story and write a summary
of how prices react by event type, sentiment and source.

Usage: .venv/bin/python scripts/run_event_study.py
Writes reports/news_event_study.md
"""

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.database.connection import get_connection
from backend.agents.news.event_study_runner import run_all, study_report


def _cell(s):
    if not s or not s.get("n"):
        return "n/a"
    t = s.get("t_stat")
    return f"{s['mean_pct']:+.2f}% (t {t:.1f})" if t is not None else f"{s['mean_pct']:+.2f}%"


def main():
    conn = get_connection()
    try:
        new = run_all(conn)
        rep = study_report(conn)
    finally:
        conn.close()
    lines = [
        "# News event study", "",
        f"Generated {date.today()}. {rep['events']} story-company events; {new} newly computed.",
        f"Method: {rep['method']}. Benchmark {rep['benchmark']}.",
        "Observations are one per company, session and group (same-day filings share one reaction).", "",
        "Columns are mean cumulative abnormal return with t-statistic; |t| below 2 is not distinguishable from noise.", "",
    ]
    for title, rows in (("By event type", rep["by_event_type"]), ("By lexicon sentiment", rep["by_sentiment"]), ("By source", rep["by_source"])):
        lines += [f"## {title}", "", "| Group | n | Pre [-5,-1] | Day 0 | [0,1] | [0,5] | [0,20] |", "|---|---|---|---|---|---|---|"]
        for r in rows:
            lines.append(f"| {r['group']} | {r['n']} | {_cell(r['car_pre_5'])} | {_cell(r['car_0'])} | {_cell(r['car_0_1'])} | {_cell(r['car_0_5'])} | {_cell(r['car_0_20'])} |")
        lines.append("")
    v = rep["sentiment_validation"]
    lines += ["## Does headline sentiment predict the reaction?", "",
              f"n = {v.get('n')}, direction agreement {v.get('direction_agreement')}, Spearman {v.get('spearman')}: {v.get('interpretation', v.get('note'))}.", ""]
    out = ROOT / "reports" / "news_event_study.md"
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:4]))
    print(f"Report: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
