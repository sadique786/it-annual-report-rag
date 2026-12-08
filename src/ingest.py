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
import json
import re
import sys

import pypdfium2 as pdfium

from config import CHUNK_OVERLAP, CHUNK_WORDS, CHUNKS_FILE, DATA, PAGES_FILE, REPORTS, REPORTS_DIR


def clean(text: str) -> str:
    text = text.replace("￾", "").replace("­", "").replace("\r", "\n")
    text = text.replace("`", "₹")      # Infosys font encodes the rupee sign as a backtick
    # TCS font encodes the rupee sign as "H": "(H crore)", "H2,55,324 crore"
    text = re.sub(r"\bH(?=\s?(?:crore|lakh|[\d,.]+\s?(?:crore|lakh)))", "₹", text)
    text = re.sub(r"-\n(?=[a-z])", "", text)        # re-join hyphenated words
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pages():
    DATA.mkdir(parents=True, exist_ok=True)
    rows = []
    for rep in REPORTS:
        pdf = pdfium.PdfDocument(str(REPORTS_DIR / rep["file"]))
        for i in range(len(pdf)):
            text = clean(pdf[i].get_textpage().get_text_range())
            rows.append({**{k: rep[k] for k in ("company", "title", "fy")},
                         "page": i + 1, "text": text})
        print(f"{rep['company']}: {len(pdf)} pages", file=sys.stderr)
    with open(PAGES_FILE, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return rows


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
                "page": p["page"], "text": piece,
            })
    with open(CHUNKS_FILE, "w") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    return chunks


if __name__ == "__main__":
    pages = extract_pages()
    chunks = chunk_pages(pages)
    print(f"{len(pages)} pages -> {len(chunks)} chunks", file=sys.stderr)
