"""
Explainer agent: a local LLM (Ollama) writes a plain-language explanation of
an analysis, citing the underlying data for every sentence.

Pipeline
1. Facts: the Risk & Reward report and the specialist evidence it used
   (fundamental research report, technical forecast, multi-source news,
   market regime) are flattened into numbered facts with their sources.
2. Retrieval: high-priority facts are always included; for a question, the
   remaining facts are ranked by BM25 against it.
3. Generation: the model must answer in JSON sentences, each citing fact ids.
4. Grounding check: a sentence is kept only if it cites known facts and every
   number in it appears in those facts (rounding tolerated). Dropped
   sentences are reported, so the explanation never states an unchecked number.
5. Fallback: without Ollama, a deterministic summary of the key facts is
   returned with the same citations.

The explainer never recommends buying or selling.
"""

import json
import logging
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from backend.agents.common.evidence_store import AgentEvidenceStore
from backend.agents.explainer.facts import Fact, build_facts
from backend.agents.explainer.llm import DEFAULT_MODEL, OllamaClient

logger = logging.getLogger(__name__)

SECTIONS = ["summary", "fundamentals", "technicals", "news_and_market", "risks"]

SYSTEM_PROMPT = """You explain stock analyses for Indian equities to a careful investor.
Rules:
- Use ONLY the numbered facts provided. Do not use outside knowledge.
- Each list item is ONE sentence that cites the 1-3 fact ids it relies on, e.g. {"text": "...", "cites": ["F3"]}.
- Copy numbers exactly as written in the facts. Never compute, round differently or invent numbers.
- Describe signals with the exact words used in the facts (for example the regime name or signal label).
- If a fact says an estimate is heuristic or a model has no demonstrated skill, say so.
- Mention disagreements between signals when the facts show them.
- Do not recommend buying, selling or holding, and do not give personal advice.
Return JSON: {"summary": [{"text": "...", "cites": ["F1"]}], "fundamentals": [...], "technicals": [...],
"news_and_market": [...], "risks": [...]}. Use 1-4 short sentences per section."""

QUESTION_PROMPT = """You answer questions about a stock analysis for Indian equities.
Rules:
- Use ONLY the numbered facts provided. If they do not answer the question, say what is missing.
- Each list item is ONE sentence citing the 1-3 fact ids it relies on.
- Copy numbers exactly as written in the facts. Never compute or invent numbers.
- Do not recommend buying, selling or holding.
Return JSON: {"answer": [{"text": "...", "cites": ["F1"]}]} with 2-5 items."""

_NUM = re.compile(r"(?<![A-Za-z])[-+]?\d[\d,]*\.?\d*")
_TOKEN = re.compile(r"[a-z0-9]+")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def _numbers(text: str) -> List[float]:
    out = []
    for m in _NUM.findall(text):
        try:
            out.append(float(m.replace(",", "").rstrip(".")))
        except ValueError:
            continue
    return out


_STOPWORDS = {"the", "a", "an", "of", "to", "in", "on", "for", "and", "with", "as", "at", "by", "is", "its", "it",
              "from", "over", "this", "that", "are", "was", "has", "have", "be", "stock", "company", "s", "which"}


def _content_tokens(text: str) -> set:
    return {t for t in _TOKEN.findall(text.lower()) if t not in _STOPWORDS and not t.isdigit()}


def _num_match(n: float, p: float) -> bool:
    return abs(n - p) <= max(0.051, 0.006 * abs(p))


_QUOTED = re.compile(r"['\"\u2018\u2019\u201c\u201d]([^'\"\u2018\u2019\u201c\u201d]{3,60})['\"\u2018\u2019\u201c\u201d]")
_LABELS = ("bullish", "bearish", "attractive", "unattractive", "risk-off", "expansion", "outperform", "underperform",
           "overvalued", "undervalued", "expensive", "cheap")


def unsupported_labels(sentence: str, facts: List[Fact]) -> List[str]:
    """Quoted phrases and verdict words must appear in the data, not be invented."""
    corpus = " ".join(f.text.lower() for f in facts)
    bad = [q for q in _QUOTED.findall(sentence) if q.lower().strip() not in corpus]
    low = sentence.lower()
    for lab in _LABELS:
        if re.search(r"(?<![a-z-])" + re.escape(lab) + r"(?![a-z-])", low) and not re.search(
                r"(?<![a-z-])" + re.escape(lab) + r"(?![a-z-])", corpus):
            bad.append(lab)
    return bad


def attribute(sentence: str, facts: List[Fact], llm_cites: List[str]) -> Tuple[Optional[List[str]], List[float]]:
    """
    Choose the facts that support a sentence. Every number in the sentence must
    appear in a fact; among the facts containing a number, the one sharing the
    most words with the sentence is cited. Sentences without numbers keep the
    model's citations if they share wording with them. Returns (cites, missing
    numbers); cites is None when the sentence is unsupported.
    """
    toks = _content_tokens(sentence)
    nums = [n for n in _numbers(sentence) if not (1990 <= abs(n) <= 2100) and abs(n) > 1e-9]
    by_id = {f.fid: f for f in facts}
    chosen: List[str] = []
    missing: List[float] = []
    for n in nums:
        cands = [f for f in facts if any(_num_match(n, p) for p in _numbers(f.text))]
        if not cands:
            missing.append(n)
            continue
        best = max(cands, key=lambda f: (len(toks & _content_tokens(f.text)), f.fid in llm_cites))
        if best.fid not in chosen:
            chosen.append(best.fid)
    if missing:
        return None, missing
    if not nums:
        own = [c for c in llm_cites if c in by_id and len(toks & _content_tokens(by_id[c].text)) >= 2]
        if not own:
            ranked = sorted(facts, key=lambda f: -len(toks & _content_tokens(f.text)))
            own = [f.fid for f in ranked[:2] if len(toks & _content_tokens(f.text)) >= 3]
        chosen = own[:3]
    return (chosen[:4] or None), []


class BM25:
    def __init__(self, docs: List[str], k1: float = 1.4, b: float = 0.75):
        self.docs = [_TOKEN.findall(d.lower()) for d in docs]
        self.avg = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.k1, self.b = k1, b

    def scores(self, query: str) -> List[float]:
        q = _TOKEN.findall(query.lower())
        out = []
        for d in self.docs:
            tf = Counter(d)
            s = 0.0
            for t in q:
                if t in tf:
                    s += self.idf.get(t, 0) * tf[t] * (self.k1 + 1) / (tf[t] + self.k1 * (1 - self.b + self.b * len(d) / self.avg))
            out.append(s)
        return out


@dataclass
class Explanation:
    symbol: str
    as_of: Optional[str]
    question: Optional[str]
    mode: str                      # 'llm' or 'deterministic'
    model: Optional[str]
    sections: Dict[str, List[Dict[str, Any]]]
    markdown: str
    citations: Dict[str, Dict[str, Any]]
    grounding: Dict[str, Any]
    warnings: List[str] = field(default_factory=list)
    generated_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def select_facts(facts: List[Fact], question: Optional[str], limit: int = 45) -> List[Fact]:
    core = [f for f in facts if f.priority == 1]
    rest = [f for f in facts if f.priority != 1]
    if question:
        sc = BM25([f.text for f in rest]).scores(question)
        rest = [f for _, f in sorted(zip(sc, rest), key=lambda t: -t[0])]
    return core + rest[: max(0, limit - len(core))]


class ExplainerAgent:
    def __init__(self, connection=None, llm: Optional[OllamaClient] = None):
        self.store = AgentEvidenceStore(connection=connection)
        self.llm = llm or OllamaClient()

    # -- data -------------------------------------------------------------

    def load_bundle(self, rr: Dict[str, Any]) -> Dict[str, Optional[Dict[str, Any]]]:
        refs = rr.get("evidence_references") or {}
        bundle = {}
        for agent, key in (("FUNDAMENTAL", "fundamental_analysis_id"), ("TECHNICAL", "technical_analysis_id"),
                           ("NEWS", "news_analysis_id"), ("MARKET_INTELLIGENCE", "market_analysis_id")):
            aid = refs.get(key)
            bundle[agent] = self.store.get_analysis(int(aid)) if aid else None
        return bundle

    # -- generation -------------------------------------------------------

    def explain(self, rr: Dict[str, Any], rr_analysis_id: Optional[int] = None, question: Optional[str] = None,
                as_of: Optional[date] = None, use_llm: bool = True) -> Explanation:
        facts = build_facts(rr, self.load_bundle(rr), rr_analysis_id)
        by_id = {f.fid: f for f in facts}
        chosen = select_facts(facts, question)
        warnings: List[str] = []

        raw_sections: Optional[Dict[str, List[Dict]]] = None
        mode, model = "deterministic", None
        if use_llm and self.llm.available():
            try:
                raw_sections = self._generate(chosen, question)
                mode, model = "llm", self.llm.model
            except Exception as ex:
                warnings.append(f"Local LLM failed ({ex}); showing a deterministic summary instead.")
        elif use_llm:
            warnings.append("Local LLM (Ollama) is not running; showing a deterministic summary instead.")
        if raw_sections is None:
            raw_sections = self._deterministic(chosen, question)

        sections, kept, dropped = {}, 0, []
        context = list(chosen)
        seen_text = set()
        for name, sentences in raw_sections.items():
            out = []
            for s in sentences or []:
                text = str(s.get("text", "")).strip()
                llm_cites = [str(c).strip("[] ") for c in (s.get("cites") or [])]
                text = re.sub(r"\s*\[(F\d+(?:,\s*F\d+)*)\]", "", text)
                # Check sentence by sentence so one bad clause does not hide good ones
                for sent in _SENT.split(text):
                    sent = sent.strip()
                    key = sent.lower()
                    if not sent or key in seen_text:
                        continue
                    seen_text.add(key)
                    bad = unsupported_labels(sent, context)
                    if bad:
                        dropped.append({"text": sent, "reason": f"labels not found in the data: {bad}"})
                        continue
                    cites, missing = attribute(sent, context, llm_cites)
                    if cites is None:
                        reason = f"numbers not found in the data: {missing}" if missing else "no supporting fact"
                        dropped.append({"text": sent, "reason": reason})
                        continue
                    out.append({"text": sent, "cites": cites})
                    kept += 1
            sections[name] = out

        used = sorted({c for sec in sections.values() for s in sec for c in s["cites"]}, key=lambda x: int(x[1:]))
        citations = {c: by_id[c].to_dict() for c in used}
        total = kept + len(dropped)
        grounding = {
            "sentences_kept": kept, "sentences_dropped": len(dropped), "dropped": dropped[:10],
            "grounded_share": round(kept / total, 3) if total else None,
            "facts_available": len(facts), "facts_in_context": len(chosen),
        }
        if dropped:
            warnings.append(f"{len(dropped)} generated sentence(s) were removed because they were not supported by the cited data.")

        return Explanation(
            symbol=rr.get("symbol"), as_of=str(as_of) if as_of else rr.get("data_as_of"), question=question,
            mode=mode, model=model, sections=sections, markdown=self._markdown(rr, sections, citations, question),
            citations=citations, grounding=grounding, warnings=warnings,
        )

    def _generate(self, facts: List[Fact], question: Optional[str]) -> Dict[str, List[Dict]]:
        listing = "\n".join(f"[{f.fid}] ({f.section}) {f.text}" for f in facts)
        if question:
            msgs = [{"role": "system", "content": QUESTION_PROMPT},
                    {"role": "user", "content": f"Facts:\n{listing}\n\nQuestion: {question}"}]
        else:
            msgs = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": f"Facts:\n{listing}\n\nExplain this analysis."}]
        raw = self.llm.chat(msgs, json_format=True, max_tokens=2000)
        data = json.loads(raw)
        if question:
            return {"answer": data.get("answer") or []}
        return {k: data.get(k) or [] for k in SECTIONS}

    @staticmethod
    def _deterministic(facts: List[Fact], question: Optional[str]) -> Dict[str, List[Dict]]:
        groups = {"summary": ["risk_reward"], "fundamentals": ["fundamental"], "technicals": ["technical"],
                  "news_and_market": ["news", "market"]}
        out: Dict[str, List[Dict]] = {k: [] for k in groups}
        if question:
            return {"answer": [{"text": f.text, "cites": [f.fid]} for f in facts[:6]]}
        for name, secs in groups.items():
            picks = [f for f in facts if f.section in secs and f.priority == 1][:4]
            out[name] = [{"text": f.text, "cites": [f.fid]} for f in picks]
        out["risks"] = [{"text": f.text, "cites": [f.fid]} for f in facts if f.text.startswith("Caveat")][:3]
        return out

    @staticmethod
    def _markdown(rr: Dict[str, Any], sections: Dict[str, List[Dict]], citations: Dict[str, Dict], question: Optional[str]) -> str:
        titles = {"summary": "Summary", "fundamentals": "Fundamentals", "technicals": "Technicals",
                  "news_and_market": "News and market", "risks": "Risks and caveats", "answer": "Answer"}
        lines = [f"### {rr.get('company_name', rr.get('symbol'))} ({rr.get('symbol')}), data as of {rr.get('data_as_of')}"]
        if question:
            lines.append(f"*Question:* {question}")
        for name, sents in sections.items():
            if not sents:
                continue
            lines.append(f"\n**{titles.get(name, name)}**")
            lines.append(" ".join(f"{s['text']} {''.join(f'[{c}]' for c in s['cites'])}" for s in sents))
        if citations:
            lines.append("\n**Sources**")
            for cid, f in citations.items():
                ref = f" (analysis #{f['analysis_id']})" if f.get("analysis_id") else ""
                lines.append(f"- [{cid}] {f['text']} — {f['source']}{ref}")
        lines.append("\n*Generated from stored analysis data. Not investment advice.*")
        return "\n".join(lines)

    def save(self, exp: Explanation, company_id: Optional[int] = None, pit_as_of: Optional[date] = None) -> Optional[int]:
        try:
            return self.store.save_analysis(
                entity_id=exp.symbol, agent_type="EXPLAINER", structured_output=exp.to_dict(),
                data_as_of=date.fromisoformat(str(exp.as_of)[:10]) if exp.as_of else date.today(),
                company_id=company_id, agent_version="1.0",
                confidence_score=exp.grounding.get("grounded_share"),
                input_lineage={"mode": exp.mode, "model": exp.model,
                               "cited_analysis_ids": sorted({c["analysis_id"] for c in exp.citations.values() if c.get("analysis_id")})},
                pit_as_of=pit_as_of,
            )
        except Exception as ex:
            logger.warning("Failed to save explanation: %s", ex)
            return None
