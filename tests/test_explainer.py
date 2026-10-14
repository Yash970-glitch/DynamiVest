"""Tests for the cited explainer (no LLM needed)."""

import unittest

from backend.agents.explainer.agent import BM25, ExplainerAgent, attribute, select_facts, unsupported_labels
from backend.agents.explainer.facts import Fact, build_facts


def _facts():
    return [
        Fact("F1", "fundamental", "Revenue CAGR 5y is 10.2% (FY2021-FY2026).", 0.102, "%", "income_statement", 7, priority=1),
        Fact("F2", "fundamental", "Net margin is 22.2% (FY2026).", 0.222, "%", "income_statement", 7),
        Fact("F3", "market", "Market regime is 'Systemic Risk-Off' with overall market health 30.4/100.", 30.4, "", "market", 9, priority=1),
        Fact("F4", "technical", "The technical model projects a median +0.83% over 21 trading days.", 0.83, "pct", "technical", 8),
    ]


class FakeLLM:
    def __init__(self, payload=None, up=True):
        self.payload, self.up, self.model = payload, up, "fake"

    def available(self):
        return self.up

    def chat(self, *a, **k):
        import json
        return json.dumps(self.payload)


class FakeStore:
    def get_analysis(self, aid):
        return None

    def save_analysis(self, **kw):
        return 1


class TestGrounding(unittest.TestCase):
    def test_number_must_exist_and_is_attributed(self):
        cites, missing = attribute("Revenue grew at a 10.2% CAGR over five years.", _facts(), ["F4"])
        self.assertEqual(cites, ["F1"])
        cites, missing = attribute("Revenue grew at a 14.0% CAGR.", _facts(), ["F1"])
        self.assertIsNone(cites)
        self.assertEqual(missing, [14.0])

    def test_invented_labels_rejected(self):
        self.assertEqual(unsupported_labels("The regime is 'Bullish Expansion'.", _facts()), ["Bullish Expansion", "bullish", "expansion"])
        self.assertEqual(unsupported_labels("The regime is 'Systemic Risk-Off'.", _facts()), [])

    def test_bm25_ranks_relevant_fact_first(self):
        f = _facts()
        sc = BM25([x.text for x in f]).scores("net margin")
        self.assertEqual(max(range(len(sc)), key=lambda i: sc[i]), 1)

    def test_priority_facts_always_selected(self):
        sel = select_facts(_facts(), "net margin", limit=3)
        self.assertIn("F1", [x.fid for x in sel])
        self.assertIn("F3", [x.fid for x in sel])


class TestExplainerAgent(unittest.TestCase):
    RR = {"symbol": "TEST", "company_name": "Test Ltd", "data_as_of": "2026-08-28",
          "expected_return": {"long_term_12m": {"expected_return_pct": 12.5, "uncertainty_range_lower": -5,
                                                "uncertainty_range_upper": 30, "primary_anchor": "x", "is_heuristic": True}},
          "historical_risk": {"volatility_252d": 25.0, "beta_nifty50": 0.9, "max_drawdown": 30, "current_drawdown": 10,
                              "var_95_1d": 2.0, "cvar_95_1d": 3.0},
          "warnings": ["Expected returns are heuristic."], "evidence_references": {}}

    def _agent(self, llm):
        a = ExplainerAgent.__new__(ExplainerAgent)
        a.store, a.llm = FakeStore(), llm
        return a

    def test_hallucinated_sentences_are_dropped(self):
        llm = FakeLLM({"summary": [
            {"text": "The 12-month expected return estimate is 12.50%.", "cites": ["F1"]},
            {"text": "Analysts expect 40% upside.", "cites": ["F1"]},
        ]})
        e = self._agent(llm).explain(self.RR)
        texts = [s["text"] for s in e.sections["summary"]]
        self.assertEqual(texts, ["The 12-month expected return estimate is 12.50%."])
        self.assertEqual(e.grounding["sentences_dropped"], 1)
        self.assertIn("F1", e.citations)

    def test_fallback_without_llm_is_cited(self):
        e = self._agent(FakeLLM(up=False)).explain(self.RR)
        self.assertEqual(e.mode, "deterministic")
        self.assertTrue(e.sections["summary"])
        self.assertTrue(all(s["cites"] for sec in e.sections.values() for s in sec))
        self.assertIn("Not investment advice", e.markdown)


if __name__ == "__main__":
    unittest.main()
