"""Step 1 + 2 of the pipeline: extract text page by page, then chunk it.

Why page by page?  Every answer must cite a page.  If we keep the page
number attached to every piece of text from the very first step, citations
come for free later.  If we merged the whole PDF into one string first we
would lose that link forever.

Why chunk?  A retriever compares the question to *passages*.  Whole pages
can hold 3-4 unrelated topics (a page can talk about attrition AND
dividends), which dilutes the match.  Tiny chunks lose context ("it grew
4.2%" - what grew?).  ~220 words with 50 words of overlap is a middle
ground; the overlap means a fact sitting on a chunk boundary still appears
whole in at least one chunk.  Chunks never cross a page boundary, so every
chunk maps to exactly one citable page.

Author: Sadique
"""
import collections
import json
import re
import sys

import pypdfium2 as pdfium

from config import CHUNK_OVERLAP, CHUNK_WORDS, CHUNKS_FILE, DATA, PAGES_FILE, REPORTS, REPORTS_DIR

# ------------------------------------------------------------ currency glyphs
# Some PDF fonts map the rupee sign to another character: Infosys's to "`",
# TCS's to "H" and "J".  Instead of hard-coding those, we look for any single
# character that keeps appearing exactly where a currency sign belongs
# ("H84,329 crore", "(J in crore)", "J1 each") and treat it as ₹ for that report.
MONEY_AFTER = r"(?:\s?\d[\d,.]*\s?(?:crores?|lakhs?|cr\b|million|mn\b|billion|bn\b)|\s?(?:in )?(?:crores?|lakhs?)\b|\d[\d,.]*/-|\d+ each\b)"
GLYPH_CANDIDATE = r"(?<![A-Za-z0-9₹$€£])([A-HJ-Z`^~|¥¤])"     # uppercase letters (not I), odd symbols
LEGIT = set("$€£")


def detect_currency_glyphs(texts, min_hits=3):
    """Return the characters that stand in for ₹ in this report."""
    hits = collections.Counter(m.group(1) for t in texts
                               for m in re.finditer(GLYPH_CANDIDATE + "(?=" + MONEY_AFTER + ")", t))
    return {g for g, n in hits.items() if n >= min_hits and g not in LEGIT}


def fix_currency(text, glyphs):
    for g in glyphs:
        text = re.sub(r"(?<![A-Za-z0-9])" + re.escape(g) + "(?=" + MONEY_AFTER + ")", "₹", text)
    return text


def clean(text: str, glyphs=("`",)) -> str:
    text = text.replace("\ufffe", "").replace("\u00ad", "").replace("\r", "\n")
    text = fix_currency(text, glyphs)
    text = re.sub(r"-\n(?=[a-z])", "", text)        # re-join hyphenated words
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# -------------------------------------------------- running headers / footers
def _shape(line):
    return re.sub(r"\d+", "#", line.strip().lower())


def strip_running_lines(rows, min_share=0.3, min_pages=4):
    """Remove lines that repeat on many pages of one report (running headers,
    footers, disclaimers).  Otherwise "Integrated Annual Report 2025-26" or a
    footer gets glued onto the first sentence of every page."""
    counts = collections.Counter()
    for r in rows:
        counts.update({_shape(l) for l in r["text"].split("\n") if len(l.strip()) >= 12})
    limit = max(min_pages, min_share * len(rows))
    running = {k for k, n in counts.items() if n >= limit}
    for r in rows:
        r["text"] = "\n".join(l for l in r["text"].split("\n") if _shape(l) not in running)
    return running


# ---------------------------------------------------------------- table rows
PERIOD = re.compile(r"\b(?:FY\s?\'?\d{2,4}(?:-\d{2})?|fiscal\s20\d\d|20\d\d-\d\d|(?:March|Mar|December|Dec)\.?\s(?:31,\s)?20\d\d|20\d\d)\b",
                    re.I)
NUM = r"\(?-?[₹$]?\d[\d,]*(?:\.\d+)?%?\)?"
PROSE_END = re.compile(r"(?:[,;]|\b(?:is|was|were|are|of|the|and|or|to|in|at|by|for|from|with|on|as|than|about|over|under|act|regulations?|section|rules?))$", re.I)
ROW = re.compile(rf"^(?P<label>[^\d₹$(\-][^\n]*?[A-Za-z)%][^\n]*?)\s+(?P<nums>{NUM}(?:\s+{NUM})*)\s*$")


def rebuild_tables(text):
    """Turn table rows into sentences that keep their column headers.

    A PDF table comes out as lines like
        FY 2026 FY 2025
        Finance costs 41.2 52.6
    which a sentence splitter reads as one endless "sentence".  We find
    header lines made of periods, then rewrite each following row that has
    one number per period as  "Finance costs (FY 2026: 41.2; FY 2025: 52.6)."
    Rows we can't map (different number of values) still become their own
    sentence: "Label: 31 | 11,216.1 | 30 | 10,854.3."  Numbers are never changed.
    """
    out, periods = [], []
    for line in text.split("\n"):
        found = PERIOD.findall(line)
        rest = PERIOD.sub("", line)
        if len(found) >= 2 and len(re.findall(r"[A-Za-z]{2,}", rest)) <= 4:
            periods = [re.sub(r"\s+", " ", f) for f in found]
            out.append(line)
            continue
        m = ROW.match(line.strip())
        label = m.group("label").strip() if m else ""
        if m and len(label.split()) <= 10 and not PROSE_END.search(label):
            label = label.rstrip(":")
            nums = m.group("nums").split()
            if periods and len(nums) == len(periods):
                out.append(f"{label} (" + "; ".join(f"{p}: {n}" for p, n in zip(periods, nums)) + ").")
                continue
            if len(nums) >= 2:
                out.append(f"{label}: " + " | ".join(nums) + ".")
                continue
        if len(line.split()) >= 12:          # back in prose: forget the header
            periods = []
        out.append(line)
    return "\n".join(out)


_MAPPED = re.compile(r" \(((?:[^():;\n]+: [^;()\n]+; )*[^():;\n]+: [^;()\n]+)\)\.")
_PIPED = re.compile(r": ((?:\S+ \| )+\S+)\.(?=\n|$)")


def untable(text):
    """Undo rebuild_tables() so a quote copied from the PDF can still be found:
    "Finance costs (FY 2026: 41.2; FY 2025: 52.6)."  ->  "Finance costs 41.2 52.6"."""
    text = _MAPPED.sub(lambda m: " " + " ".join(x.split(": ", 1)[1] for x in m.group(1).split("; ")), text)
    return _PIPED.sub(lambda m: " " + m.group(1).replace(" | ", " "), text)


# ------------------------------------------------------------------------ OCR
def ocr_page(page, scale=300 / 72):
    """Scanned page -> text with Tesseract.  Returns '' if OCR isn't installed."""
    try:
        import pytesseract
        img = page.render(scale=scale).to_pil()
        return pytesseract.image_to_string(img)
    except Exception as e:  # pytesseract or the tesseract binary missing
        print(f"  OCR unavailable ({type(e).__name__}); page left empty", file=sys.stderr)
        return ""


def extract_pages(reports=None):
    """Read every report page by page.  Per report: detect currency glyphs,
    OCR pages that have no text layer, find printed page numbers, strip
    running headers/footers, and rebuild table rows."""
    DATA.mkdir(parents=True, exist_ok=True)
    rows = []
    for rep in reports or REPORTS:
        pdf = pdfium.PdfDocument(str(REPORTS_DIR / rep["file"]))
        raw, ocr = [], []
        for i in range(len(pdf)):
            t = pdf[i].get_textpage().get_text_range()
            if len(t.strip()) < 30 and any(o.type == pdfium.raw.FPDF_PAGEOBJ_IMAGE
                                           for o in pdf[i].get_objects()):
                t, flag = ocr_page(pdf[i]) or t, True
            else:
                flag = False
            raw.append(t)
            ocr.append(flag)
        glyphs = detect_currency_glyphs(raw) | {"`"}
        company_rows = []
        for i, t in enumerate(raw):
            w, h = pdf[i].get_size()
            company_rows.append({**{k: rep[k] for k in ("company", "title", "fy")},
                                 "sector": rep.get("sector", "common"), "period_end": rep.get("period_end", ""),
                                 "basis": rep.get("basis", "consolidated"),
                                 "page": i + 1, "spread": w > h, "ocr": ocr[i],
                                 "text": clean(t, glyphs)})
        add_printed_labels(company_rows)          # needs the raw headers/footers
        running = strip_running_lines(company_rows)
        for r in company_rows:
            r["text"] = rebuild_tables(r["text"])
        rows += company_rows
        n = sum(r["printed"] is not None for r in company_rows)
        print(f"{rep['company']}: {len(pdf)} pages, printed page number on {n}, OCR on {sum(ocr)}, "
              f"currency glyphs {sorted(glyphs - {'`'}) or '-'}, {len(running)} running header/footer lines removed",
              file=sys.stderr)
    with open(PAGES_FILE, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return rows


def add_printed_labels(rows):
    """Find the page number printed on each page (often differs from the PDF
    page index: covers, inserts, two-page spreads).  A number in the page's
    header/footer is accepted only if the offset (printed - pdf) agrees with
    at least 3 neighbouring pages - a single stray "12" is not trusted.
    Spreads (landscape pages holding two printed pages) get no label."""
    def candidates(t):
        edge = t[:120] + " " + t[-120:]
        return {int(x) for x in re.findall(r"(?<![\d,.₹])(\d{1,3})(?![\d,.%])", edge) if 0 < int(x) <= 700}
    offs = [{c - r["page"] for c in candidates(r["text"])} for r in rows]
    for i, r in enumerate(rows):
        r["printed"] = None
        if r["spread"]:
            continue
        cnt = collections.Counter(o for j in range(max(0, i - 6), min(len(rows), i + 7))
                                  if j != i for o in offs[j])
        best = [(cnt[o], o) for o in offs[i] if cnt[o] >= 3]
        if best:
            r["printed"] = r["page"] + max(best)[1]


def chunk_pages(pages):
    chunks = []
    step = CHUNK_WORDS - CHUNK_OVERLAP
    for p in pages:
        words = p["text"].split()
        if len(words) < 15:          # covers, photo pages, blank spreads
            continue
        for n, start in enumerate(range(0, max(len(words) - CHUNK_OVERLAP, 1), step)):
            piece = " ".join(words[start:start + CHUNK_WORDS])
            chunks.append({
                "id": f"{p['company']}-p{p['page']}-c{n}",
                "company": p["company"], "title": p["title"], "fy": p["fy"],
                "page": p["page"], "printed": p["printed"], "text": piece,
                "sector": p.get("sector", "common"), "period_end": p.get("period_end", ""),
                "basis": p.get("basis", "consolidated"),
            })
    with open(CHUNKS_FILE, "w") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    return chunks


if __name__ == "__main__":
    missing = [r["file"] for r in REPORTS if not (REPORTS_DIR / r["file"]).exists()]
    if missing:
        have = PAGES_FILE.exists() and CHUNKS_FILE.exists()
        print(f"Missing PDFs in {REPORTS_DIR}: {', '.join(missing)}.\n"
              + ("data/pages.jsonl and data/chunks.jsonl are already in the repo, so you can "
                 "skip this step and run: python src/build_index.py" if have else
                 "Download them (see the source register in README.md) and run again."),
              file=sys.stderr)
        sys.exit(0 if have else 1)
    pages = extract_pages()
    chunks = chunk_pages(pages)
    print(f"{len(pages)} pages -> {len(chunks)} chunks", file=sys.stderr)
