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


def clean(text: str) -> str:
    text = text.replace("￾", "").replace("­", "").replace("\r", "\n")
    text = text.replace("`", "₹")      # Infosys font encodes the rupee sign as a backtick
    # TCS font encodes the rupee sign as "H": "(H crore)", "H2,55,324 crore", "H 31/-"
    text = re.sub(r"\bH(?=\s?(?:crore|lakh|[\d,.]+\s?(?:crore|lakh)|\d[\d,.]*/-))", "₹", text)
    text = re.sub(r"-\n(?=[a-z])", "", text)        # re-join hyphenated words
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pages():
    DATA.mkdir(parents=True, exist_ok=True)
    rows = []
    for rep in REPORTS:
        pdf = pdfium.PdfDocument(str(REPORTS_DIR / rep["file"]))
        company_rows = []
        for i in range(len(pdf)):
            w, h = pdf[i].get_size()
            text = clean(pdf[i].get_textpage().get_text_range())
            company_rows.append({**{k: rep[k] for k in ("company", "title", "fy")},
                                 "page": i + 1, "spread": w > h, "text": text})
        add_printed_labels(company_rows)
        rows += company_rows
        n = sum(r["printed"] is not None for r in company_rows)
        print(f"{rep['company']}: {len(pdf)} pages, printed page number found on {n}", file=sys.stderr)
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
