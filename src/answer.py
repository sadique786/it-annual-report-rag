"""Step 5: grounded answering with citations and honest refusals.

Refusal / verification layers, in order:
  Gate 0  scope rules from the brief: other companies, share-price targets,
          investment advice, forecasts, and years outside the reports' window.
  Gate 1  evidence coverage: the question's key words (or their synonyms)
          must appear TOGETHER in at least one retrieved passage.
  Gate 2  the LLM itself may answer NOT_FOUND.
  Check A citation validation: every [S#] must be a source we sent; an answer
          with no valid citation becomes a refusal.
  Check B per-sentence grounding: every factual sentence must carry its own
          valid citation, and every number in it must literally occur in the
          source(s) that sentence cites.  Sentences that fail are removed
          (and shown to the user); if nothing survives, we refuse.
          Limitation: this proves the number is ON the cited page, not that it
          belongs to the metric the sentence names.
          This catches the classic small-model error of citing the right
          page but mistyping 13.7 as 17.3.

Without an LLM we answer *extractively*: the best sentences, quoted verbatim
with their pages (Assumption 3 of the brief), with a sentence-level gate so
an unrelated sentence is never presented as an answer.

Author: Sadique
"""
import math
import re
from dataclasses import dataclass, field

import llm
from config import ALIASES, COMPANIES, FISCAL_YEARS, PACKS, REPORT_YEARS, company_list_text
from retrieve import get_retriever
from textutil import expand_query, tokenize

NOT_FOUND = "Not found in the reports."
MIN_COVERAGE = 0.6
MIN_SENTENCE_COVERAGE = 0.6

OUT_OF_SCOPE = (r"\b(share|stock) price\b|\bpredict|\bforecast|\bshould i (buy|sell|invest)|"
                r"\btarget price\b|\bbuy or sell\b|\bnext year\b|\bin the future\b")


def _peer_pattern():
    """Well-known companies from the active sector packs that are NOT in the corpus."""
    own = {n for names in ALIASES.values() for n in names}
    peers = {p.lower() for pack in PACKS.values() for p in pack.get("peers", [])} - own
    if not peers:
        return None
    alts = "|".join(re.escape(p).replace(r"\ ", r"\s?") for p in sorted(peers, key=len, reverse=True))
    return re.compile(rf"\b({alts})\b")


OTHER_COMPANIES = _peer_pattern()
# A capitalised name the question uses as a company ("Wipro's", "does Zomato")
# that appears NOWHERE in the corpus is treated as a company we don't cover.
ENTITY = re.compile(r"(?:\b(?:does|did|do|of|for|at|is|was|has|have|about)\s+|^)([A-Z][\w&.-]+(?:\s[A-Z][\w&.-]+)*)(?='s\b|\s+(?:have|has|had|do|did|does|employ|pay|earn|report|make|sell)\b)")


def build_system_prompt() -> str:
    years = ", ".join(FISCAL_YEARS) or "the stated fiscal years"
    return f"""You answer questions about the annual reports of {company_list_text()} \
({years}) using ONLY the numbered sources provided.

Rules:
- Every factual sentence must end with one or more citations like [S2] or [S1][S4].
- Use only facts stated in the sources. Do not use outside knowledge, news, or estimates.
- Copy numbers exactly as written in the source, with their units (e.g. "₹ crore", "US$", "%"). \
Do not round, convert or calculate.
- Say which fiscal year a number belongs to when the source shows more than one year.
- If several companies are asked about, answer for each and say plainly if one is missing.
- If the sources do not contain the answer, reply with exactly: NOT_FOUND
- Be concise: at most 6 sentences or a short bullet list."""


SYSTEM_PROMPT = build_system_prompt()


@dataclass
class Answer:
    text: str
    citations: list = field(default_factory=list)   # dicts: company, title, page, printed, quote
    refused: bool = False
    mode: str = "extractive"                         # claude | ollama | extractive | gate
    coverage: float = 0.0
    sources: list = field(default_factory=list)
    removed: list = field(default_factory=list)      # sentences dropped by number grounding


def page_ref(src) -> str:
    """'TCS p.41 (printed 70)' - PDF page first, printed page when known."""
    p = f"{src['company']} p.{src['page']}"
    return p + (f" (printed {src['printed']})" if src.get("printed") else "")


def _cite(src, quote=None):
    return {"company": src["company"], "title": src["title"], "page": src["page"],
            "printed": src.get("printed"), "quote": (quote or src["text"])[:300]}


def merge_by_page(hits):
    """Several chunks of the same page become ONE source, so the model and the
    user see one citation per page instead of 'p.31, p.31, p.31'."""
    pages, order = {}, []
    for h in hits:
        key = (h.chunk["company"], h.chunk["page"])
        if key not in pages:
            pages[key] = dict(h.chunk, parts=[h.chunk])
            order.append(key)
        else:
            pages[key]["parts"].append(h.chunk)
    merged = []
    for key in order:
        src = pages[key]
        parts = sorted(src.pop("parts"), key=lambda c: c["id"])
        text = parts[0]["text"]
        for p in parts[1:]:                       # remove the 50-word overlap
            words = p["text"].split()
            tail = " ".join(text.split()[-60:])
            k = next((i for i in range(min(60, len(words)), 0, -1)
                      if " ".join(words[:i]) in tail), 0)
            text += " " + " ".join(words[k:])
        src["text"] = text
        merged.append(src)
    return merged


def scope_check(question, r):
    ql = question.lower()
    if re.search(OUT_OF_SCOPE, ql):
        return (NOT_FOUND + " Share prices, forecasts and investment advice are outside "
                "what the annual reports disclose.")
    covered = f"This system only covers the reports of {company_list_text()}"
    named = OTHER_COMPANIES.findall(ql) if OTHER_COMPANIES else []
    if named:   # refuse even when a covered company is ALSO named ("Wipro vs TCS")
        return (NOT_FOUND + f" {covered}, not {named[0].title()}. Ask about the covered "
                "companies on their own.")
    own = {n for names in ALIASES.values() for n in names}
    for m in ENTITY.finditer(question):
        name = m.group(1)
        if name.lower() not in own and name.split()[0] not in {"What", "How", "Who", "Which", "When",
                                                                "Where", "Why", "The", "Did", "Does"} \
                and r is not None and not r.in_vocabulary(name):
            return NOT_FOUND + f" {covered}; \u201c{name}\u201d does not appear in any of them."
    years = [int(y) for y in re.findall(r"\b(?:fy\s?)?(20\d\d|19\d\d)\b", ql)]
    if any(y < REPORT_YEARS[0] or y > REPORT_YEARS[1] for y in years) or (
            re.search(r"\bwill\b", ql) and any(y >= REPORT_YEARS[1] for y in years)):
        return (NOT_FOUND + f" The reports cover {', '.join(FISCAL_YEARS) or 'their fiscal years'} "
                "(with a few years of history); they say nothing about that year.")
    return None


def answer(question: str, backend: str | None = None, companies: list | None = None) -> Answer:
    """companies: force retrieval to these companies (used by compare view)."""
    r = get_retriever()
    msg = scope_check(question, r)                                 # Gate 0
    if msg:
        return Answer(msg, refused=True, mode="gate")
    hits, companies = r.search(question, companies=companies)
    cov = r.coverage(question, hits)
    sources = merge_by_page(hits)

    if cov < MIN_COVERAGE:                                         # Gate 1
        return Answer(NOT_FOUND, refused=True, mode="gate", coverage=cov, sources=sources)

    backend = llm.resolve_backend(backend)
    if backend in ("claude", "ollama"):
        try:
            return _llm_answer(question, sources, cov, backend)
        except Exception as e:  # network/key/model problems -> still answer, extractively
            print(f"LLM ({backend}) failed ({type(e).__name__}: {e}); falling back to extractive")
    return _extractive_answer(question, sources, cov, r)


def compare(question: str, backend: str | None = None, companies: list | None = None) -> dict:
    """'Compare all three': run the same question once per company so each
    gets its own retrieval budget, refusal decision and citations.  Runs the
    three in parallel threads (LLM calls are I/O-bound)."""
    from concurrent.futures import ThreadPoolExecutor

    get_retriever()   # load once before threads start
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {c: ex.submit(answer, question, backend, [c]) for c in (companies or COMPANIES)}
    return {c: f.result() for c, f in futs.items()}


# ----------------------------------------------------------------- LLM path
NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def _nums(text):
    out = set()
    for n in NUM.findall(text):
        try:
            out.add(float(n.replace(",", "")))
        except ValueError:
            pass
    return out


def _is_connective(sent):
    """Lines that state no fact: headings, 'Here is the comparison:' intros."""
    s = sent.strip().lstrip("#*-• ").strip()
    return (not s or s.endswith(":") or len(s.split()) <= 3) and not NUM.search(s)


def ground_numbers(text, sources):
    """Check B. Returns (kept_text, removed_sentences)."""
    kept, removed = [], []
    for sent in re.split(r"(?<=[.!?\]])\s+(?=[A-Z₹\-•*])|\n+", text):
        if not sent.strip():
            continue
        refs = [int(n) for n in re.findall(r"\[S(\d+)\]", sent) if 1 <= int(n) <= len(sources)]
        nums = _nums(re.sub(r"\[S\d+\]", "", sent))
        if not refs:
            if _is_connective(sent):
                kept.append(sent.strip())
            else:                                   # factual sentence without its own citation
                removed.append(re.sub(r"\[S\d+\]", "", sent).strip() + "  (no citation)")
            continue
        if nums:
            src_nums = set().union(*(_nums(sources[i - 1]["text"]) for i in refs))
            if not nums <= src_nums:
                removed.append(re.sub(r"\[S\d+\]", "", sent).strip())
                continue
        kept.append(sent.strip())
    return "\n".join(kept), removed


def _llm_answer(question, sources, cov, backend) -> Answer:
    ctx = "\n\n".join(f"[S{i+1}] {page_ref(c)} | {c['title']}\n{c['text']}"
                      for i, c in enumerate(sources))
    try:
        text = llm.generate(backend, SYSTEM_PROMPT, f"Sources:\n{ctx}\n\nQuestion: {question}")
    except llm.LLMRefusal:
        return Answer(NOT_FOUND, refused=True, mode=backend, coverage=cov, sources=sources)

    if "NOT_FOUND" in text and len(re.sub(r"\[S\d+\]", "", text)) < 60:      # Gate 2
        return Answer(NOT_FOUND, refused=True, mode=backend, coverage=cov, sources=sources)

    text, removed = ground_numbers(text, sources)                           # Check B
    valid = sorted({int(n) for n in re.findall(r"\[S(\d+)\]", text) if 1 <= int(n) <= len(sources)})
    if not valid:                                                           # Check A
        why = ("no sentence could be verified against its cited page" if removed
               else "the model produced no verifiable citation")
        return Answer(f"{NOT_FOUND} ({why})", refused=True, mode=backend, coverage=cov,
                      sources=sources, removed=removed)
    text = re.sub(r"\[S(\d+)\]", lambda m: (f"[{page_ref(sources[int(m.group(1)) - 1])}]"
                  if 1 <= int(m.group(1)) <= len(sources) else ""), text)
    return Answer(text, [_cite(sources[n - 1]) for n in valid], mode=backend, coverage=cov,
                  sources=sources, removed=removed)


# ----------------------------------------------------------- extractive path
def _split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z₹(])", text) if len(s.split()) >= 5]


def _window(sentence, terms, size=45):
    """Long table-like 'sentences' are trimmed to the 45 words around the
    densest cluster of query terms."""
    words = sentence.split()
    if len(words) <= size + 10:
        return sentence
    hits = [i for i, w in enumerate(words) if set(tokenize(w)) & terms]
    if not hits:
        return " ".join(words[:size]) + " …"
    best = max(range(len(words)), key=lambda s: sum(s <= h < s + size for h in hits))
    return ("… " if best else "") + " ".join(words[best:best + size]) + " …"


TABLE_ROW = re.compile(r"\((?:[^():;]+: [^;()]+; )*[^():;]+: [^;()]+\)\.$|: (?:\S+ \| )+\S+\.$")
TABLE_ROW_WEIGHT = 0.6


def _extractive_answer(question, sources, cov, r) -> Answer:
    """Score every sentence by IDF-weighted overlap with the (expanded) question."""
    ignore = {t for names in ALIASES.values() for n in names for t in tokenize(n)}
    base = [t for t in set(tokenize(question)) if t not in ignore and len(t) > 2]
    qtoks, syn = expand_query(question)
    q_all = set(qtoks) - ignore
    idf = r.bm25.idf
    w = {t: max(idf.get(t, 8.0), 0.5) for t in base}
    scored = []
    for c in sources:
        for s in _split_sentences(c["text"]):
            st = set(tokenize(s))
            covered = sum(w[t] for t in base if t in st or syn.get(t, set()) & st)
            sent_cov = covered / sum(w.values()) if w else 1.0
            score = sum(max(idf.get(t, 0), 0) for t in q_all & st)
            if re.search(r"\d", s):            # numeric questions usually want numbers
                score *= 1.15
            if TABLE_ROW.search(s):            # short table rows score high on density alone;
                score *= TABLE_ROW_WEIGHT      # prefer a prose sentence when one answers it
            scored.append((score / math.sqrt(len(st) + 5), sent_cov, s, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    picked, seen_co, seen_txt = [], {}, set()
    for score, sent_cov, s, c in scored:
        if (score <= 0 or sent_cov < MIN_SENTENCE_COVERAGE or s in seen_txt
                or seen_co.get(c["company"], 0) >= 2):
            continue
        seen_txt.add(s)
        picked.append((_window(s, q_all), c))
        seen_co[c["company"]] = seen_co.get(c["company"], 0) + 1
        if len(picked) >= 4:
            break
    if not picked:     # sentence-level gate: no single sentence actually answers it
        return Answer(NOT_FOUND, refused=True, mode="extractive", coverage=cov, sources=sources)
    lines = [f"- \"{s}\" [{page_ref(c)}]" for s, c in picked]
    return Answer("Relevant passages from the reports:\n" + "\n".join(lines),
                  [_cite(c, s) for s, c in picked], mode="extractive", coverage=cov,
                  sources=sources)


if __name__ == "__main__":
    import sys
    a = answer(" ".join(sys.argv[1:]))
    print(f"[{a.mode}, coverage={a.coverage:.2f}]\n{a.text}")
    for c in a.citations:
        print(f"  - {page_ref(c)} | {c['title']}")
    for s in a.removed:
        print(f"  ! removed (number not on cited page): {s}")
