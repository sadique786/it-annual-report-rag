"""Central configuration, driven by a corpus file (corpus/*.yaml).

A corpus file lists the reports to load and, for each one, the company,
its aliases, sector, fiscal year, period end, basis (consolidated or
standalone), currency and PDF file.  Everything that used to be hard-coded
for TCS / Infosys / HCLTech is now derived from it:

  - company detection  (ALIASES)
  - scope rules        (companies outside the corpus, years outside its range)
  - the LLM prompt and refusal messages
  - which sector KPI packs and synonym files are active (packs/*.yaml)

Choose the corpus with the RAG_CORPUS environment variable (a path or a
name in corpus/); the default is corpus/default.yaml.

Author: Sadique
"""
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CORPUS_DIR = ROOT / "corpus"
PACKS_DIR = ROOT / "packs"


def corpus_path(name: str | None = None) -> Path:
    name = name or os.environ.get("RAG_CORPUS", "default")
    for p in (Path(name), ROOT / name, CORPUS_DIR / f"{name}.yaml"):
        if p.is_file():
            return p.resolve()
    raise FileNotFoundError(f"Corpus {name!r} not found (looked in ., {ROOT} and {CORPUS_DIR})")


def load_corpus(path: Path) -> dict:
    spec = yaml.safe_load(Path(path).read_text())
    for r in spec["reports"]:
        r.setdefault("aliases", [])
        r.setdefault("sector", "common")
        r.setdefault("basis", "consolidated")
        r.setdefault("currency", "INR")
        r.setdefault("title", f"{r['company']} Annual Report {r.get('fiscal_year', '')}".strip())
        r["fy"] = r.get("fiscal_year", "")
        r["period_end"] = str(r.get("period_end", ""))
    return spec


def load_packs(sectors) -> dict:
    """common.yaml plus one pack per sector in the corpus."""
    packs = {}
    for s in ["common", *sorted(set(sectors) - {"common"})]:
        f = PACKS_DIR / f"{s}.yaml"
        if f.exists():
            packs[s] = yaml.safe_load(f.read_text())
    return packs


CORPUS_FILE = corpus_path()
CORPUS = load_corpus(CORPUS_FILE)
DATA = (ROOT / CORPUS.get("data_dir", "data")).resolve()
REPORTS_DIR = (ROOT / CORPUS.get("reports_dir", "reports")).resolve()
REPORTS = CORPUS["reports"]
COMPANIES = list(dict.fromkeys(r["company"] for r in REPORTS))
SECTORS = {r["company"]: r["sector"] for r in REPORTS}
ALIASES = {c: sorted({c.lower(), *(a.lower() for r in REPORTS if r["company"] == c for a in r["aliases"])})
           for c in COMPANIES}
PACKS = load_packs(SECTORS.values())
FISCAL_YEARS = sorted({r["fy"] for r in REPORTS if r["fy"]})
_years = [int(r["period_end"][:4]) for r in REPORTS if re.match(r"\d{4}", r["period_end"])] or \
    [int(y) for fy in FISCAL_YEARS for y in re.findall(r"20\d\d", fy)] or [2026]
REPORT_YEARS = (min(_years) - 5, max(_years) + 1)   # reports carry ~5 years of history

PAGES_FILE = DATA / "pages.jsonl"
CHUNKS_FILE = DATA / "chunks.jsonl"
INDEX_DIR = DATA / "index"
METRICS_FILE = DATA / "metrics.csv"            # hand-curated, verified (takes priority)
AUTO_METRICS_FILE = DATA / "metrics_auto.csv"  # extracted + verified by extract_metrics.py
REVIEW_FILE = DATA / "metrics_review.csv"      # candidates that failed verification
XBRL_DIR = DATA / "xbrl"                       # optional XBRL instance files for cross-checks

# Chunking: ~220 words with 50 words overlap (≈300 tokens).
CHUNK_WORDS = 220
CHUNK_OVERLAP = 50

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
RERANK_MODEL = os.environ.get("RAG_RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
LLM_MODEL = os.environ.get("RAG_LLM_MODEL", "claude-opus-5-5")


def company_list_text() -> str:
    names = COMPANIES
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
