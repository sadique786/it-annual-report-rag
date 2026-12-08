"""Tests for the generalised pipeline: corpus config, sector packs, ingestion
fixes, search structures, normalisation, XBRL and metric extraction.

Author: Sadique
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
FIX = ROOT / "tests/fixtures/synthetic"


# ------------------------------------------------------------ corpus config
def test_corpus_drives_companies_aliases_and_years():
    import config
    spec = config.load_corpus(config.corpus_path("synthetic"))
    assert [r["company"] for r in spec["reports"]] == ["Vellora", "Tamarind Coast Bank", "Zenara"]
    assert config.load_packs(["banking", "pharma"]).keys() == {"common", "banking", "pharma"}


def test_every_pack_is_valid():
    import re

    import yaml
    for f in (ROOT / "packs").glob("*.yaml"):
        p = yaml.safe_load(f.read_text())
        for s in p.get("synonyms", []):
            re.compile(s["ask"])
        for m in p.get("metrics", []):
            assert m["kind"] in {"money", "percent", "count", "per_share"}, (f.name, m["id"])
            re.compile(m["match"])


def test_unknown_company_refused_with_generated_message():
    from answer import scope_check

    class FakeRetriever:
        def in_vocabulary(self, w):
            return w.lower() in {"revenue"}
    msg = scope_check("What was Zomato's revenue?", FakeRetriever())
    assert msg and "Zomato" in msg and "TCS, Infosys and HCLTech" in msg
    assert scope_check("What was TCS's revenue?", FakeRetriever()) is None


# ---------------------------------------------------------------- ingestion
def test_currency_glyph_detected_generically():
    from ingest import detect_currency_glyphs, fix_currency
    pages = ["Revenue was H84,329 crore.", "Paid H 32 crores", "(H in crore)", "Hyderabad office opened",
             "Q 5 crore"]
    g = detect_currency_glyphs(pages)
    assert g == {"H"}
    assert fix_currency("Profit of H1,200 crore at Hyderabad", g) == "Profit of ₹1,200 crore at Hyderabad"


def test_running_footer_removed():
    from ingest import strip_running_lines
    rows = [{"text": f"Body text page {i}\nSYNTHETIC TEST DOCUMENT. All figures are invented. {i}"} for i in range(8)]
    strip_running_lines(rows)
    assert all("SYNTHETIC" not in r["text"] for r in rows)


def test_table_rows_rebuilt_and_reversible():
    from ingest import rebuild_tables, untable
    t = "Particulars FY 2026 FY 2025\nFinance costs 41.2 52.6\nTotal 110 39,799.0 126 45,588.0"
    out = rebuild_tables(t)
    assert "Finance costs (FY 2026: 41.2; FY 2025: 52.6)." in out
    assert "Total: 110 | 39,799.0 | 126 | 45,588.0." in out
    assert "Finance costs 41.2 52.6" in untable(out)


def test_ocr_reads_scanned_page():
    pytest.importorskip("pytesseract")
    import shutil
    if not shutil.which("tesseract"):
        pytest.skip("tesseract binary not installed")
    import pypdfium2 as pdfium

    from ingest import ocr_page
    pdf = pdfium.PdfDocument(str(FIX / "Zenara_AR_CY25.pdf"))
    assert pdf[6].get_textpage().get_text_range().strip() == ""          # really scanned
    assert "9,870" in ocr_page(pdf[6])


# ------------------------------------------------------------------- search
def test_sparse_bm25_matches_rank_bm25():
    from rank_bm25 import BM25Okapi

    from search_index import SparseBM25
    docs = [["tcs", "revenue", "grew"], ["infosys", "attrition", "fell"], ["revenue", "revenue", "margin"],
            ["hcl", "dividend"]]
    a, b = BM25Okapi(docs), SparseBM25(docs)
    for q in (["revenue"], ["attrition", "revenue"], ["dividend", "dividend"]):
        assert np.allclose(a.get_scores(q), b.get_scores(q), atol=1e-5)


def test_vector_store_filters():
    from search_index import VectorStore
    v = np.eye(4, dtype=np.float32)
    s = VectorStore(v)
    assert list(s.search(v[0], 2, ids=[1, 2, 3]))[0] in {1, 2, 3}
    assert 0 not in s.search(v[0], 3, ids=[1, 2, 3])


# ------------------------------------------------------------ normalisation
def test_unit_and_currency_conversion():
    from normalize import convert
    assert convert(4812.6, "INR crore")[0] == pytest.approx(4812.6)
    assert convert(48126, "INR million")[0] == pytest.approx(4812.6)
    v, u, note = convert(100, "USD million", fx={"USD_INR": {"rate": 85, "date": "2025-12-31", "source": "test"}})
    assert v == pytest.approx(850) and u == "INR crore" and "85" in note
    assert convert(100, "USD million")[0] is None                       # no rate: refuse to mix


def test_comparable_flags_period_basis_and_definitions():
    import config
    from normalize import comparable
    rows = pd.DataFrame([
        {"company": "A", "metric_id": "ebitda_margin", "value": 15.0, "unit": "%", "basis": "consolidated",
         "period_end": "2026-03-31", "note": ""},
        {"company": "B", "metric_id": "ebitda_margin", "value": 22.4, "unit": "%", "basis": "standalone",
         "period_end": "2025-12-31", "note": ""}])
    _, w = comparable(rows, config.load_packs(["pharma"]))
    text = " ".join(w)
    assert "consolidated and standalone" in text and "different months" in text and "Definitions differ" in text


# --------------------------------------------------------------------- XBRL
def test_xbrl_skips_segment_contexts():
    from xbrl import load_facts
    f = load_facts(FIX / "xbrl/Vellora.xml")
    assert f[("RevenueFromOperations", "2026-03-31")] == 48126000000     # whole company, not the segment


# --------------------------------------------------------------- extraction
def test_verify_rejects_quotes_not_on_page():
    from extract_metrics import Candidate, verify
    m = {"kind": "percent"}
    c = Candidate("X", "nim", "NIM", 3.62, "%", "2026", "FY2025-26", "", "consolidated", 4,
                  "Net interest margin (%) 3.62 3.48", "test")
    assert verify(c, "KPIs\nNet interest margin (%) (FY 2026: 3.62; FY 2025: 3.48).", m).status == "verified"
    c2 = Candidate("X", "nim", "NIM", 3.9, "%", "2026", "FY2025-26", "", "consolidated", 4,
                   "Net interest margin was 3.9%", "test")
    assert verify(c2, "Net interest margin was 3.62%", m).status == "review"


def test_llm_extractor_output_is_verified(monkeypatch):
    import extract_metrics as E
    import llm
    src = [{"company": "Vellora", "page": 7, "text": "EBITDA was ₹722.4 crore and the EBITDA margin was 15.0%."}]
    rep = {"company": "Vellora", "fy": "FY2025-26", "period_end": "2026-03-31"}
    metric = {"id": "ebitda_margin", "name": "EBITDA margin", "kind": "percent", "match": "ebitda margin"}
    monkeypatch.setattr(llm, "generate", lambda *a: json.dumps([
        {"value": 15.0, "unit": "%", "period": "FY2026", "source": "S1",
         "quote": "the EBITDA margin was 15.0%"},
        {"value": 17.0, "unit": "%", "period": "FY2026", "source": "S1",       # invented by the model
         "quote": "the EBITDA margin was 17.0%"}]))
    cands = E.llm_candidates(metric, rep, src, "claude")
    status = [E.verify(c, src[0]["text"], metric).status for c in cands]
    assert status == ["verified", "review"]


def test_rule_extractor_on_synthetic_corpus_is_accurate():
    """Runs extraction on the synthetic corpus in a subprocess and scores it."""
    import subprocess
    env = {**__import__("os").environ, "RAG_CORPUS": "synthetic"}
    data = ROOT / "data/corpora/synthetic"
    if not (data / "index/bm25.pkl").exists():
        for step in ("src/ingest.py", "src/build_index.py"):
            subprocess.run([sys.executable, step], cwd=ROOT, env=env, check=True, capture_output=True)
    subprocess.run([sys.executable, "src/extract_metrics.py", "--backend", "extractive"], cwd=ROOT, env=env,
                   check=True, capture_output=True)
    import csv
    truth = [r for n in ("Vellora", "TamarindCoast", "Zenara")
             for r in csv.DictReader(open(FIX / f"{n}_metrics_truth.csv"))]
    auto = list(csv.DictReader(open(data / "metrics_auto.csv")))
    ok = sum(any(a["company"] == t["company"] and a["metric_id"] == t["metric_id"] and a["period"] == t["period"]
                 and abs(float(a["value"]) - float(t["value"])) < 1e-6 for a in auto) for t in truth)
    assert ok >= 27, f"{ok}/{len(truth)}"           # 30/30 when written
    assert any(a["status"] == "verified+xbrl" for a in auto)
