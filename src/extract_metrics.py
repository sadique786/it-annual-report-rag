"""Automatic metric extraction, with proof.

For every report in the corpus and every metric in its sector packs
(packs/common.yaml + packs/<sector>.yaml):

  1. Retrieve the pages most likely to hold the metric (same hybrid search
     the Q&A uses, filtered to that company and fiscal year).
  2. Propose candidates:
       - LLM extractor (Claude or Ollama, when available): reads the pages and
         returns value, unit, period and the EXACT quote it took it from.
       - Rule extractor (always): sentences and rebuilt table rows that match
         the metric's regex, with a number of the right kind (%, money,
         count, per share) next to it.
  3. VERIFY every candidate.  It is accepted only if
       a) its quote occurs on the cited page, and
       b) its value occurs in that quote, and
       c) it passes a sanity check for its kind (0-100 for most %, etc.).
     Anything that fails goes to the review list with the reason.
  4. Cross-check against XBRL when an instance file is available
     (data/.../xbrl/<company>.xml): a mismatch sends the row to review.

Hand-curated rows in metrics.csv always win over extracted ones.

Outputs (in the corpus data_dir):
  metrics_auto.csv     accepted rows: value, unit, period, page, quote, method, status
  metrics_review.csv   rejected candidates and why

Run:  python src/extract_metrics.py [--backend auto|extractive|claude|ollama]
Author: Sadique
"""
import argparse
import csv
import json
import re
import sys
from dataclasses import asdict, dataclass, field

import llm
from answer import merge_by_page
from config import (AUTO_METRICS_FILE, METRICS_FILE, PACKS, PAGES_FILE, REPORTS, REVIEW_FILE,
                    XBRL_DIR)
from ingest import untable
from retrieve import get_retriever

FIELDS = ["company", "metric_id", "metric", "value", "unit", "period", "fiscal_year", "period_end",
          "basis", "page", "quote", "method", "status", "note"]


@dataclass
class Candidate:
    company: str
    metric_id: str
    metric: str
    value: float
    unit: str
    period: str
    fiscal_year: str
    period_end: str
    basis: str
    page: int
    quote: str
    method: str
    score: float = 0.0
    status: str = ""
    note: str = ""
    reasons: list = field(default_factory=list)


# ------------------------------------------------------------------ helpers
NUM = r"\(?-?\d[\d,]*(?:\.\d+)?\)?"
MONEY_UNIT = re.compile(r"(?:(?:₹|rs\.?|inr|us\$|usd|\$)\s?(?:in\s)?)?(crores?|cr\b|lakhs?|million|mn\b|billion|bn\b)",
                        re.I)
CURRENCY = re.compile(r"(us\$|usd|\$)|(₹|rs\.?|inr)", re.I)


def to_float(s):
    s = s.strip()
    neg = s.startswith("(") and s.endswith(")") or s.startswith("-")
    v = float(re.sub(r"[^\d.]", "", s) or "nan")
    return -v if neg else v


def norm_text(s):
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip().lower()


def money_unit(text, page_text):
    """'₹ crore' / 'US$ million' from the sentence, else from a page-level note
    such as '(₹ in crore)' or 'Consolidated, ₹ crore unless stated otherwise'."""
    for src in (text, page_text):
        m = MONEY_UNIT.search(src)
        if m:
            raw = m.group(1).lower()
            scale = ("crore" if raw.startswith("cr") else "lakh" if raw.startswith("lakh")
                     else "million" if raw in ("million", "mn") else "billion")
            window = src[max(0, m.start() - 12):m.end()]
            cur = CURRENCY.search(window) or CURRENCY.search(src)
            currency = "USD" if cur and cur.group(1) else "INR"
            return f"{currency} {scale}"
    return None


def year_of(period) -> str:
    """'2026-03-31', 'FY 2026', 'fiscal 2026', '2025-26', 'FY26', 'March 31, 2026' -> '2026'."""
    p = str(period or "")
    m = re.match(r"\s*(20\d\d)-\d\d-\d\d", p)
    if m:
        return m.group(1)
    m = re.search(r"(20\d\d)\s?[-–/]\s?(\d\d)\b", p)
    if m and (int(m.group(1)[2:]) + 1) % 100 == int(m.group(2)):
        return str(int(m.group(1)) + 1)
    m = re.search(r"\b(20\d\d)\b", p)
    if m:
        return m.group(1)
    m = re.search(r"FY\s?'?(\d\d)\b", p, re.I)
    return "20" + m.group(1) if m else ""


def report_year(rep):
    return year_of(rep.get("period_end", "")) or year_of(rep.get("fy", ""))


def sentences(text):
    for line in text.split("\n"):
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z₹(])", line):
            if len(s.split()) >= 3:
                yield s.strip()


ROW_MAPPED = re.compile(r"^(?P<label>.+?) \((?P<cells>(?:[^():;]+: [^;()]+; )*[^():;]+: [^;()]+)\)\.$")


def rule_candidates(metric, rep, sources):
    """Sentences / table rows that name the metric and carry a number of its kind."""
    kind, out = metric["kind"], []
    match = re.compile(metric["match"], re.I)
    exclude = re.compile(metric["exclude"], re.I) if metric.get("exclude") else None
    ryear = report_year(rep)
    other_basis = re.compile(r"\bstandalone\b" if rep.get("basis", "consolidated") == "consolidated"
                             else r"\bconsolidated\b", re.I)
    for rank, src in enumerate(sources):
        rank = 0.3 * rank                        # gentle preference for the best-ranked pages
        for s in sentences(src["text"]):
            m = match.search(s)
            if not m or (exclude and exclude.search(s)) or other_basis.search(s):
                continue
            row = ROW_MAPPED.match(s)
            if row:                                     # table row with periods
                label = row.group("label")
                if not match.search(label):
                    continue
                for cell in row.group("cells").split("; "):
                    per, val = cell.split(": ", 1)
                    unit = _unit_for(kind, label + " " + val, src["text"])
                    if unit is None or not re.fullmatch(NUM + "%?", val.strip()):
                        continue
                    out.append(_cand(metric, rep, src, s, to_float(val), unit, year_of(per) or ryear,
                                     "rule:table", _bonus(metric, label, src) / (1 + rank)))
                continue
            # prose: "227,181 employees" - a count or amount right BEFORE the name
            if kind in ("count", "money"):
                pre = re.search(r"(" + NUM + r")\s+(?:[a-z]+\s){0,2}$", s[max(0, m.start() - 40):m.start()])
                if pre and not re.fullmatch(r"(?:19|20)\d\d", pre.group(1)):
                    unit = _unit_for(kind, pre.group(0), src["text"], prose=True, after=s[m.start():m.start() + 25])
                    if unit:
                        out.append(_cand(metric, rep, src, s, to_float(pre.group(1)), unit, ryear, "rule:prose",
                                         1.3 * _bonus(metric, s, src) / (1 + rank)))
                        continue
            # prose: first qualifying number after the metric's name
            tail = s[m.start():m.end() + 90]         # the number must sit inside or close after the name
            for num in re.finditer(NUM + r"(?P<pct>\s?%)?", tail):
                if re.fullmatch(r"\(?(?:19|20)\d\d\)?", num.group(0).strip()):
                    continue                             # a year, not a value
                ctx = tail[max(0, num.start() - 8): num.end() + 25]
                unit = _unit_for(kind, ctx, src["text"], prose=True, pct=bool(num.group("pct")),
                                 after=tail[num.end(): num.end() + 25], before=tail[max(0, num.start() - 8):num.start()])
                if unit is None:
                    continue
                val = to_float(num.group(0).replace("%", ""))
                yr = re.match(r"[^.;]{0,30}?\b(?:in|for|during|of)\s+((?:FY|fiscal)\s?'?\d{2,4}(?:-\d\d)?|20\d\d(?:-\d\d)?)",
                              tail[num.end():], re.I)
                out.append(_cand(metric, rep, src, s, val, unit, year_of(yr.group(1)) if yr else ryear, "rule:prose",
                                 1.3 * _bonus(metric, s, src) / (1 + rank)))
                break
    return out


def _unit_for(kind, ctx, page_text, prose=False, pct=None, after="", before=""):
    big = re.match(r"\s?(?:crores?|cr\b|lakhs?|million|mn\b|billion|bn\b)", after, re.I)
    if kind == "percent":
        return "%" if (pct or (pct is None and ("%" in ctx or "(%)" in ctx))) else None
    if pct:
        return None
    if kind == "money":
        return money_unit(ctx, "" if prose else page_text)
    if kind == "per_share":
        if big:
            return None
        cur = "USD" if re.search(r"(?:us\$|usd|\$)\s?$", before, re.I) else "INR"
        if not prose or re.search(r"(?:₹|rs\.?|inr|us\$|usd|\$)\s?$", before, re.I) or \
                re.match(r"\s?per (?:equity )?share", after, re.I):
            return f"{cur} per share"
        return None
    if kind == "count":
        if big or re.match(r"\s?(?:per cent|years?|months?|days?|countries|nations|offices|cities)\b", after, re.I):
            return None
        return "number"
    return None


def _bonus(metric, text, src):
    """Prefer evidence that names the metric exactly and comes from consolidated pages."""
    b = 1.0
    if metric["name"].lower() in text.lower():
        b *= 1.5
    head = src["text"][:400].lower()
    if "standalone" in head and src.get("basis", "consolidated") == "consolidated":
        b *= 0.5
    if "consolidated" in head:
        b *= 1.2
    return b


def _cand(metric, rep, src, quote, value, unit, period, method, score):
    return Candidate(rep["company"], metric["id"], metric["name"], value, unit, period, rep["fy"],
                     rep.get("period_end", ""), rep.get("basis", "consolidated"), src["page"], quote,
                     method, score)


# ---------------------------------------------------------------- LLM path
LLM_PROMPT = """From the numbered sources, extract the metric "{name}" for {company} \
({kind}; {hint}). Return ONLY a JSON list. Each item:
{{"value": number, "unit": "e.g. INR crore, USD million, %, number, INR per share", \
"period": "fiscal year the value belongs to, e.g. FY2026", "source": "S#", \
"quote": "the exact sentence or table row copied verbatim from that source"}}
Copy the quote exactly. Include the previous year too if the same source gives it. \
If the metric is not stated, return []."""


def llm_candidates(metric, rep, sources, backend):
    ctx = "\n\n".join(f"[S{i + 1}] page {s['page']}\n{s['text']}" for i, s in enumerate(sources[:6]))
    prompt = LLM_PROMPT.format(name=metric["name"], company=rep["company"], kind=metric["kind"],
                               hint=metric.get("definition", metric.get("query", "")))
    try:
        raw = llm.generate(backend, "You extract numbers from annual reports. Output JSON only.",
                           f"Sources:\n{ctx}\n\n{prompt}")
        items = json.loads(re.search(r"\[.*\]", raw, re.S).group(0))
    except Exception as e:
        print(f"  LLM extraction failed for {rep['company']} {metric['id']}: {type(e).__name__}", file=sys.stderr)
        return []
    out = []
    for it in items:
        try:
            src = sources[int(str(it["source"]).lstrip("S")) - 1]
            out.append(_cand(metric, rep, src, str(it["quote"]), float(it["value"]), str(it["unit"]),
                             year_of(str(it.get("period", ""))) or report_year(rep), f"llm:{backend}", 2.0))
        except (KeyError, ValueError, IndexError, TypeError):
            continue
    return out


# ----------------------------------------------------------------- verify
def verify(c: Candidate, page_text: str, metric) -> Candidate:
    page = norm_text(page_text) + "\n" + norm_text(untable(page_text))
    q = norm_text(c.quote).rstrip(".")
    if not q or q not in page:
        c.reasons.append("quote not found on the cited page")
    nums = [to_float(n) for n in re.findall(NUM, c.quote)]
    if not any(abs(abs(n) - abs(c.value)) < 1e-9 for n in nums):
        c.reasons.append("value does not appear in the quote")
    if metric["kind"] == "percent" and not (-100 <= c.value <= 100):
        c.reasons.append("percentage outside -100..100")
    if "min" in metric and c.value < metric["min"] or "max" in metric and c.value > metric["max"]:
        c.reasons.append(f"value outside the plausible range {metric.get('min', '-')}..{metric.get('max', '-')}")
    if metric["kind"] in ("count", "money", "per_share") and c.value < 0:
        c.reasons.append("negative value for a non-negative metric")
    c.status = "verified" if not c.reasons else "review"
    return c


# ---------------------------------------------------------------- XBRL
def xbrl_check(c: Candidate, metric, facts):
    """facts: {(local_name, period_end): value_in_rupees}.  Only money metrics with xbrl tags."""
    if c.status != "verified" or metric["kind"] != "money" or not metric.get("xbrl") or not facts:
        return c
    if not c.unit.startswith("INR"):
        return c
    from normalize import SCALE
    scale = SCALE.get(c.unit.split()[-1], None)
    for tag in metric["xbrl"]:
        for (name, end), v in facts.items():
            if name == tag and year_of(end) == c.period:
                if scale and abs(v / scale - c.value) <= 0.01 * abs(c.value) + 0.05:
                    c.status, c.note = "verified+xbrl", f"matches XBRL {tag}"
                else:
                    c.status = "review"
                    c.reasons.append(f"XBRL {tag} says {v / scale if scale else v:,.1f}, report text says {c.value:,}")
                return c
    return c


# ------------------------------------------------------------------- main
def curated_rows():
    if not METRICS_FILE.exists():
        return []
    return [r for r in csv.DictReader(open(METRICS_FILE))]


def extract(backend="extractive", companies=None, verbose=False):
    from xbrl import load_facts
    r = get_retriever()
    pages = {(p["company"], p["page"]): p["text"] for p in map(json.loads, open(PAGES_FILE))}
    accepted, review = [], []
    for rep in REPORTS:
        if companies and rep["company"] not in companies:
            continue
        facts = load_facts(XBRL_DIR / f"{rep['company']}.xml", rep.get("period_end", ""))
        metrics = [m for s in ("common", rep.get("sector", "common")) for m in PACKS.get(s, {}).get("metrics", [])]
        seen_ids = set()
        for metric in metrics:
            if metric["id"] in seen_ids:
                continue
            seen_ids.add(metric["id"])
            hits, _ = r.search(metric["query"], companies=[rep["company"]], years=[rep["fy"]] if rep["fy"] else None)
            sources = merge_by_page(hits)
            cands = rule_candidates(metric, rep, sources)
            if backend in ("claude", "ollama"):
                cands = llm_candidates(metric, rep, sources, backend) + cands
            best, ok = {}, []
            for c in cands:
                verify(c, pages.get((c.company, c.page), ""), metric)
                xbrl_check(c, metric, facts)
                if c.status.startswith("verified"):
                    ok.append(c)
                elif not all(x.startswith("value outside") for x in c.reasons):
                    review.append(c)              # implausible values are noise, not worth a review
            # consensus: a value stated on several pages (MD&A, highlights, notes) is
            # more likely the headline figure than one found on a single page
            pages_for = {}
            for c in ok:
                pages_for.setdefault((c.period, c.value), set()).add(c.page)
            for c in ok:
                c.score *= 1 + 0.5 * (len(pages_for[(c.period, c.value)]) - 1)
                if c.period not in best or c.score > best[c.period].score:
                    best[c.period] = c
            accepted += best.values()
            if verbose:
                for c in best.values():
                    print(f"  {rep['company']:10} {metric['id']:20} {c.period} {c.value:>12,} {c.unit:14} p.{c.page} {c.method}")
    return accepted, review


def write(accepted, review):
    curated = {(r["company"], r.get("metric_id", ""), r.get("fiscal_year", "")) for r in curated_rows()}
    rows = []
    for c in accepted:
        d = asdict(c)
        if (c.company, c.metric_id, c.fiscal_year) in curated and c.period == (year_of(c.fiscal_year) or c.period):
            d["status"] = "superseded by curated"
        rows.append(d)
    with open(AUTO_METRICS_FILE, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    with open(REVIEW_FILE, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS + ["reason"], extrasaction="ignore")
        w.writeheader()
        for c in review:
            w.writerow({**asdict(c), "reason": "; ".join(c.reasons)})
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="auto")
    ap.add_argument("--company", action="append")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    backend = llm.resolve_backend(a.backend)
    acc, rev = extract(backend, a.company, a.verbose)
    write(acc, rev)
    print(f"backend {backend}: {len(acc)} verified values -> {AUTO_METRICS_FILE.name}, "
          f"{len(rev)} candidates for review -> {REVIEW_FILE.name}", file=sys.stderr)
