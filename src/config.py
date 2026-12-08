"""Central configuration: which reports we ingest and where artefacts go.

Author: Sadique
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REPORTS_DIR = ROOT / "reports"          # put the three PDFs here (see README)

# NOTE: the PDF files are named *_FY25 but every one of them is the
# Integrated Annual Report for fiscal 2025-26 (year ended 31-Mar-2026).
# We label them by what the report itself says, not by the file name.
REPORTS = [
    {"company": "TCS", "file": "TCS_AR_FY25.pdf",
     "title": "TCS Integrated Annual Report 2025-26", "fy": "FY2025-26"},
    {"company": "Infosys", "file": "Infosys_AR_FY25.pdf",
     "title": "Infosys Integrated Annual Report 2025-26", "fy": "FY2025-26"},
    {"company": "HCLTech", "file": "HCLTech_AR_FY25.pdf",
     "title": "HCLTech Annual Report 2025-26", "fy": "FY2025-26"},
]
COMPANIES = [r["company"] for r in REPORTS]

PAGES_FILE = DATA / "pages.jsonl"
CHUNKS_FILE = DATA / "chunks.jsonl"
INDEX_DIR = DATA / "index"

# Chunking: ~220 words with 50 words overlap (≈300 tokens). See README for why.
CHUNK_WORDS = 220
CHUNK_OVERLAP = 50

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
import os
LLM_MODEL = os.environ.get("RAG_LLM_MODEL", "claude-opus-5-5")
