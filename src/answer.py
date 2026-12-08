"""Step 5: grounded answering with citations and honest refusals.

Two refusal gates:
  Gate 1 (before the LLM): if the retrieved evidence doesn't even contain
          most of the question's key words, refuse.  Cheap and deterministic.
  Gate 2 (inside the LLM): the system prompt says "use ONLY the sources; if
          they do not contain the answer reply NOT_FOUND".
And one post-check:
  Citation validation: every [S#] the model cites must be one of the
          sources we sent.  An answer with zero valid citations is turned
          into a refusal - an uncited claim is a guess.

If no Claude credentials are available we fall back to an *extractive*
answer: the highest-scoring sentences, quoted verbatim with their pages
(explicitly allowed by Assumption 3 of the brief).

Author: Sadique
"""
import math
import re
from dataclasses import dataclass, field

import llm
from retrieve import get_retriever
from textutil import tokenize

NOT_FOUND = "Not found in the reports."
MIN_COVERAGE = 0.6

# Scope rules straight from the brief: other companies, share-price
# prediction and investment advice are out of scope.
OTHER_COMPANIES = r"\b(wipro|tech ?mahindra|ltimindtree|lti|mphasis|persistent|coforge|accenture|cognizant|capgemini|ibm|hexaware)\b"
OUT_OF_SCOPE = r"\b(share|stock) price (target|forecast|prediction)|\bpredict|\bforecast|\bshould i (buy|sell|invest)|\btarget price\b|\bbuy or sell\b"

SYSTEM_PROMPT = """You answer questions about the FY2025-26 annual reports of three Indian IT \
companies (TCS, Infosys, HCLTech) using ONLY the numbered sources provided.

Rules:
- Every factual sentence must end with one or more citations like [S2] or [S1][S4].
- Use only facts stated in the sources. Do not use outside knowledge, news, or estimates.
- Quote numbers exactly as written, with their units (e.g. "₹ crore", "US$ million", "%").
- If several companies are asked about, answer for each and say plainly if one is missing.
- If the sources do not contain the answer, reply with exactly: NOT_FOUND
- Be concise: at most 6 sentences or a short bullet list."""


@dataclass
class Answer:
    text: str
    citations: list = field(default_factory=list)   # dicts: company, title, page, quote
    refused: bool = False
    mode: str = "extractive"                         # claude | ollama | extractive | gate
    coverage: float = 0.0
    sources: list = field(default_factory=list)


def _cite(chunk, quote=None):
    return {"company": chunk["company"], "title": chunk["title"], "page": chunk["page"],
            "quote": (quote or chunk["text"])[:300]}


def answer(question: str, backend: str | None = None, companies: list | None = None) -> Answer:
    """companies: force retrieval to these companies (used by compare view)."""
    r = get_retriever()
    ql = question.lower()
    if re.search(OUT_OF_SCOPE, ql):
        return Answer(NOT_FOUND + " Share-price predictions and investment advice are outside "
                      "what the annual reports disclose.", refused=True, mode="gate")
    named = re.findall(OTHER_COMPANIES, ql)
    if named and r.detect_companies(question) == list(r.company_idx) and not re.search(
            r"\b(tcs|infosys|hcl)", ql):
        return Answer(NOT_FOUND + f" This system only covers the TCS, Infosys and HCLTech "
                      f"FY2025-26 reports, not {named[0].title()}.", refused=True, mode="gate")
    hits, companies = r.search(question, companies=companies)
    cov = r.coverage(question, hits)
    sources = [h.chunk for h in hits]

    if cov < MIN_COVERAGE:                       # Gate 1
        return Answer(NOT_FOUND, refused=True, mode="gate", coverage=cov, sources=sources)

    backend = llm.resolve_backend(backend)
    if backend in ("claude", "ollama"):
        try:
            return _llm_answer(question, sources, cov, backend)
        except Exception as e:  # network/key/model problems -> still answer, extractively
            print(f"LLM ({backend}) failed ({type(e).__name__}: {e}); falling back to extractive")
    return _extractive_answer(question, sources, cov, r)


def compare(question: str, backend: str | None = None) -> dict:
    """'Compare all three': run the same question once per company so each
    gets its own retrieval budget, its own refusal decision and its own
    citations.  A missing fact for one company shows up as 'not found' in
    that column instead of being silently skipped in a merged answer."""
    from config import COMPANIES
    return {c: answer(question, backend=backend, companies=[c]) for c in COMPANIES}


def _llm_answer(question, sources, cov, backend) -> Answer:
    ctx = "\n\n".join(f"[S{i+1}] {c['company']} | {c['title']} | page {c['page']}\n{c['text']}"
                      for i, c in enumerate(sources))
    try:
        text = llm.generate(backend, SYSTEM_PROMPT, f"Sources:\n{ctx}\n\nQuestion: {question}")
    except llm.LLMRefusal:
        return Answer(NOT_FOUND, refused=True, mode=backend, coverage=cov, sources=sources)

    if "NOT_FOUND" in text and len(re.sub(r"\[S\d+\]", "", text)) < 60:   # Gate 2
        return Answer(NOT_FOUND, refused=True, mode=backend, coverage=cov, sources=sources)

    # Citation validation: keep only [S#] that point at a source we sent.
    used = sorted({int(n) for n in re.findall(r"\[S(\d+)\]", text)})
    valid = [n for n in used if 1 <= n <= len(sources)]
    if not valid:
        return Answer(NOT_FOUND + " (the model produced no verifiable citation)",
                      refused=True, mode=backend, coverage=cov, sources=sources)
    text = re.sub(r"\[S(\d+)\]",
                  lambda m: (f"[{sources[int(m.group(1))-1]['company']} p.{sources[int(m.group(1))-1]['page']}]"
                             if 1 <= int(m.group(1)) <= len(sources) else ""), text)
    cites = [_cite(sources[n - 1]) for n in valid]
    return Answer(text, cites, mode=backend, coverage=cov, sources=sources)


def _split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z₹(])", text) if len(s.split()) >= 5]


def _extractive_answer(question, sources, cov, r) -> Answer:
    """Score every sentence by IDF-weighted overlap with the question."""
    q = set(tokenize(question))
    idf = r.bm25.idf
    scored = []
    for c in sources:
        for s in _split_sentences(c["text"]):
            st = set(tokenize(s))
            score = sum(max(idf.get(t, 0), 0) for t in q & st)
            if re.search(r"\d", s):            # numeric questions usually want numbers
                score *= 1.15
            scored.append((score / math.sqrt(len(st) + 5), s, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    picked, seen_co, seen_txt = [], {}, set()
    for score, s, c in scored:
        if score <= 0 or seen_co.get(c["company"], 0) >= 2 or s in seen_txt:
            continue
        seen_txt.add(s)
        picked.append((s, c))
        seen_co[c["company"]] = seen_co.get(c["company"], 0) + 1
        if len(picked) >= 4:
            break
    if not picked:
        return Answer(NOT_FOUND, refused=True, mode="extractive", coverage=cov, sources=sources)
    lines = [f"- \"{s}\" [{c['company']} p.{c['page']}]" for s, c in picked]
    return Answer("Relevant passages from the reports:\n" + "\n".join(lines),
                  [_cite(c, s) for s, c in picked], mode="extractive", coverage=cov,
                  sources=sources)


if __name__ == "__main__":
    import sys
    a = answer(" ".join(sys.argv[1:]))
    print(f"[{a.mode}, coverage={a.coverage:.2f}]\n{a.text}")
    for c in a.citations:
        print(f"  - {c['company']} | {c['title']} | page {c['page']}")
