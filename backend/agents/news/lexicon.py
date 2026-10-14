"""
Finance headline sentiment and event typing (lexicon_v1).

Deterministic, fast and explainable: each score lists the phrases that drove
it. Phrases are weighted in [-1, 1]; a negator ("not", "no", "fails to")
within three words flips a phrase. The final score is the sum of weights,
squashed with tanh so a single strong phrase gives about +/-0.6.

This is a baseline scorer. Its usefulness is measured in the event study
(does a positive score precede positive abnormal returns?), not assumed.
"""

import math
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

POSITIVE = {
    "beats estimates": 1.0, "beat estimates": 1.0, "beats street": 1.0, "above estimates": 0.9,
    "record profit": 0.9, "record revenue": 0.8, "record high": 0.6, "all-time high": 0.6,
    "profit jumps": 0.9, "profit rises": 0.7, "profit up": 0.6, "net profit rises": 0.7, "profit surges": 0.9,
    "revenue rises": 0.6, "revenue grows": 0.6, "strong growth": 0.6, "margin expands": 0.7, "margins improve": 0.7,
    "order win": 0.8, "wins order": 0.8, "bags order": 0.8, "secures order": 0.8, "order inflow": 0.6,
    "bags contract": 0.8, "wins contract": 0.8, "receives order": 0.7, "letter of award": 0.7,
    "upgrade": 0.7, "upgrades": 0.7, "upgraded": 0.7, "raises target": 0.7, "target price raised": 0.7,
    "buy rating": 0.6, "outperform": 0.5, "overweight": 0.4,
    "buyback": 0.6, "bonus issue": 0.5, "special dividend": 0.6, "dividend": 0.3, "stock split": 0.3,
    "approval": 0.4, "approves": 0.3, "usfda approval": 0.8, "gets nod": 0.5, "clears": 0.3,
    "expansion": 0.3, "capacity addition": 0.4, "new plant": 0.3, "launches": 0.2, "partnership": 0.3,
    "acquires": 0.2, "rallies": 0.5, "surges": 0.6, "soars": 0.6, "jumps": 0.5, "gains": 0.3, "rises": 0.3,
    "rebounds": 0.4, "turnaround": 0.6, "debt free": 0.6, "deleveraging": 0.5, "rating upgrade": 0.8,
    "raises guidance": 0.9, "guidance raised": 0.9, "strong demand": 0.5,
}
NEGATIVE = {
    "misses estimates": -1.0, "miss estimates": -1.0, "below estimates": -0.9, "disappoints": -0.8,
    "profit falls": -0.8, "profit drops": -0.8, "profit declines": -0.7, "net loss": -0.8, "loss widens": -0.9,
    "profit slumps": -0.9, "revenue falls": -0.7, "revenue declines": -0.7, "margin contracts": -0.7,
    "margins shrink": -0.7, "margin pressure": -0.6, "weak demand": -0.6, "slowdown": -0.5,
    "downgrade": -0.7, "downgrades": -0.7, "downgraded": -0.7, "cuts target": -0.7, "target price cut": -0.7,
    "sell rating": -0.6, "underperform": -0.5, "underweight": -0.4, "rating downgrade": -0.8,
    "cuts guidance": -0.9, "lowers guidance": -0.9, "guidance cut": -0.9,
    "penalty": -0.6, "fined": -0.6, "fine of": -0.5, "show cause": -0.6, "sebi order": -0.5, "probe": -0.6,
    "raid": -0.7, "searches": -0.4, "investigation": -0.5, "fraud": -0.9, "default": -0.9, "insolvency": -0.9,
    "warning letter": -0.7, "import alert": -0.8, "form 483": -0.5, "observations": -0.3, "recall": -0.6,
    "pledge": -0.4, "pledged": -0.4, "resigns": -0.5, "resignation": -0.5, "steps down": -0.4,
    "plunges": -0.7, "slumps": -0.6, "tanks": -0.7, "crashes": -0.8, "falls": -0.3, "drops": -0.3,
    "declines": -0.3, "plunge": -0.7, "slump": -0.6, "tank": -0.7, "crash": -0.8, "fall": -0.3, "drop": -0.3, "slips": -0.3, "lower circuit": -0.8, "52-week low": -0.5, "strike": -0.4,
    "shutdown": -0.6, "fire at": -0.6, "outage": -0.4, "lawsuit": -0.5, "litigation": -0.4, "writes off": -0.6,
    "impairment": -0.6, "exceptional loss": -0.6, "stake sale": -0.3, "block deal": -0.1, "dilution": -0.4,
}
NEGATORS = {"not", "no", "fails", "fail", "without", "denies", "deny", "unlikely"}

EVENT_RULES: List[Tuple[str, List[str]]] = [
    ("earnings", ["results", "q1", "q2", "q3", "q4", "quarterly", "earnings", "net profit", "financial result", "profit"]),
    ("guidance", ["guidance", "outlook", "forecast"]),
    ("order_win", ["order", "contract", "letter of award", "bags", "wins"]),
    ("rating_change", ["upgrade", "downgrade", "target price", "rating", "outperform", "underperform", "brokerage"]),
    ("corporate_action", ["dividend", "buyback", "bonus", "split", "record date", "rights issue"]),
    ("capital_raise", ["qip", "fund raise", "fundraise", "preferential", "ncd", "allotment", "raising"]),
    ("m_and_a", ["acquisition", "acquire", "merger", "amalgamation", "stake", "takeover", "demerger"]),
    ("regulatory", ["sebi", "rbi", "usfda", "penalty", "show cause", "probe", "investigation", "raid", "warning letter", "import alert", "nclt", "court"]),
    ("management", ["ceo", "cfo", "md ", "managing director", "resign", "appoint", "chairman", "director"]),
    ("credit_rating", ["credit rating", "crisil", "icra", "care ratings", "india ratings"]),
    ("operations", ["plant", "capacity", "launch", "expansion", "production", "shutdown", "fire"]),
    ("governance", ["pledge", "fraud", "auditor", "related party"]),
    ("meeting_disclosure", ["board meeting", "analyst", "investor meet", "con. call", "agm", "egm", "trading window", "newspaper", "transcript"]),
]


@dataclass
class LexiconScore:
    sentiment: float
    label: str
    event_type: str
    matched: List[str]

    @property
    def rationale(self) -> str:
        return ", ".join(self.matched) if self.matched else "no lexicon terms"


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9%.\- ]+", " ", text.lower())).strip()


def classify_event(text: str, category: Optional[str] = None) -> str:
    t = _norm(f"{category or ''} {text}")
    for etype, words in EVENT_RULES:
        if any(re.search(r"(?<![a-z])" + re.escape(w.strip()) + r"(?![a-z])", t) for w in words):
            return etype
    return "general"


def score_text(title: str, summary: Optional[str] = None, category: Optional[str] = None) -> LexiconScore:
    t = _norm(title + " " + (summary or "")[:400])
    hits = []
    for lex in (POSITIVE, NEGATIVE):
        for phrase, w in lex.items():
            for m in re.finditer(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])", t):
                hits.append((m.start(), m.end(), phrase, w))
    # Longest phrase wins where phrases overlap ("profit rises" absorbs "rises")
    hits.sort(key=lambda h: -(h[1] - h[0]))
    taken: List[Tuple[int, int]] = []
    total, matched = 0.0, []
    for start, end, phrase, w in hits:
        if any(start < e and end > s_ for s_, e in taken):
            continue
        taken.append((start, end))
        prefix = t[:start].split()[-3:]
        sign = -1.0 if any(p in NEGATORS for p in prefix) else 1.0
        total += sign * w
        matched.append(("not " if sign < 0 else "") + phrase)
    s = math.tanh(total * 0.7)
    label = "positive" if s > 0.15 else "negative" if s < -0.15 else "neutral"
    return LexiconScore(round(s, 4), label, classify_event(title, category), matched[:8])
