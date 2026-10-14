"""Tests for multi-source news: dedupe, lexicon, event study, relative behaviour."""

import unittest
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from backend.agents.news.lexicon import classify_event, score_text
from backend.agents.news.news_hub import canonical_url, dedupe_key, jaccard, normalise_title, title_tokens
from backend.agents.news.event_study_runner import summarise_frame
from backend.analytics.market_model import event_day_index, event_returns, relative_behaviour
from backend.providers.news.sources import parse_rss

IST = timezone(timedelta(hours=5, minutes=30))


class TestDedupe(unittest.TestCase):
    def test_publisher_suffix_and_punctuation_ignored(self):
        a = "TCS Q2 results: Net profit rises 8% - The Economic Times"
        b = "TCS Q2 results, net profit rises 8% | Moneycontrol"
        self.assertEqual(dedupe_key(a), dedupe_key(b))
        self.assertEqual(normalise_title(a), "tcs q2 results net profit rises 8")

    def test_canonical_url_drops_tracking(self):
        self.assertEqual(canonical_url("https://Example.com/a/b/?utm_source=x#frag"), "https://example.com/a/b")

    def test_near_duplicates_overlap(self):
        a = title_tokens("Infosys shares jump 5% after strong Q2 results and guidance raise")
        b = title_tokens("Infosys shares jump 5% after strong Q2 results, raises guidance")
        self.assertGreaterEqual(jaccard(a, b), 0.6)
        c = title_tokens("Reliance Jio adds subscribers in September")
        self.assertLess(jaccard(a, c), 0.2)


class TestLexicon(unittest.TestCase):
    def test_polarity(self):
        self.assertGreater(score_text("TCS net profit rises, beats estimates").sentiment, 0.5)
        self.assertLess(score_text("Infosys cuts guidance, shares plunge").sentiment, -0.5)
        self.assertEqual(score_text("Outcome of Board Meeting").label, "neutral")

    def test_longest_phrase_wins(self):
        r = score_text("Net profit rises 10%")
        self.assertEqual(r.matched, ["net profit rises"])

    def test_negation(self):
        self.assertLess(score_text("Company says it does not expect upgrade").sentiment, 0)

    def test_event_types(self):
        self.assertEqual(classify_event("XYZ bags order worth Rs 500 crore"), "order_win")
        self.assertEqual(classify_event("SEBI imposes penalty on ABC"), "regulatory")
        self.assertEqual(classify_event("Record date for dividend"), "corporate_action")


class TestRssParsing(unittest.TestCase):
    def test_entities_not_expanded(self):
        xml = b"""<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x "BOOM">]>
        <rss><channel><item><title>Hello &x;</title><link>https://a.com/1</link>
        <pubDate>Tue, 14 Oct 2026 10:00:00 +0530</pubDate></item></channel></rss>"""
        items = parse_rss(xml, "economic_times")
        self.assertEqual(len(items), 1)
        self.assertNotIn("BOOM", items[0].title)


def _synthetic_prices(n=400, beta=1.2, seed=3):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2024-01-01", periods=n)
    m = rng.normal(0.0004, 0.01, n)
    s = 0.0001 + beta * m + rng.normal(0, 0.008, n)
    return days, s, m


class TestMarketModel(unittest.TestCase):
    def test_relative_behaviour_recovers_beta(self):
        days, s, m = _synthetic_prices()
        out = relative_behaviour(pd.Series(100 * np.exp(np.cumsum(s)), index=days),
                                 pd.Series(100 * np.exp(np.cumsum(m)), index=days))
        self.assertAlmostEqual(out["1y"]["beta"], 1.2, delta=0.12)
        self.assertGreater(out["1y"]["correlation"], 0.7)

    def test_event_study_finds_injected_jump(self):
        days, s, m = _synthetic_prices()
        t0 = 300
        s = s.copy()
        s[t0] += 0.05  # +5% abnormal move on event day
        stock = pd.Series(100 * np.exp(np.cumsum(s)), index=days)
        idx = pd.Series(100 * np.exp(np.cumsum(m)), index=days)
        published = datetime.combine(days[t0].date(), datetime.min.time(), tzinfo=IST) + timedelta(hours=10)
        res = event_returns(stock, idx, published)
        self.assertEqual(res.event_day, days[t0].date())
        self.assertAlmostEqual(res.cars["car_0"], 0.05, delta=0.025)

    def test_after_hours_news_moves_to_next_session(self):
        days = pd.DatetimeIndex(pd.bdate_range("2025-01-06", periods=5))
        late = datetime(2025, 1, 6, 18, 0, tzinfo=IST)
        self.assertEqual(event_day_index(days, late), 1)
        early = datetime(2025, 1, 6, 9, 0, tzinfo=IST)
        self.assertEqual(event_day_index(days, early), 0)

    def test_same_day_filings_count_once(self):
        df = pd.DataFrame({
            "company_id": [1] * 12, "event_day": ["2025-01-01"] * 12, "event_type": ["m_and_a"] * 12,
            **{w: [0.01] * 12 for w in ("car_pre_5", "car_0", "car_0_1", "car_0_5", "car_0_20")},
        })
        self.assertEqual(summarise_frame(df, "event_type", min_n=1)[0]["n"], 1)


if __name__ == "__main__":
    unittest.main()
