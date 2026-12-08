"""Fast unit tests (no PDFs or index needed except where noted).  Run: pytest -q
Author: Sadique
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from answer import ground_numbers, scope_check  # noqa: E402
from textutil import _stem, expand_query, tokenize  # noqa: E402


def test_currency_normalised():
    assert "usd" in tokenize("US$ 30 billion") and "inr" in tokenize("₹ 2,67,021 crore")


def test_indian_commas_removed():
    assert "267021" in tokenize("₹2,67,021 crore")


def test_stemming_consistent():
    assert _stem("approve") == _stem("approved") == _stem("approves")
    assert _stem("auditors") == "auditor"


def test_paraphrase_expansion():
    toks, syn = expand_query("What is the staff turnover at Infosys?")
    assert "attrition" in toks


@pytest.mark.parametrize("q", ["What is TCS's share price target?", "Should I buy Infosys shares?",
                               "How many employees does Wipro have?", "What was TCS revenue in 2019?",
                               "What will HCLTech revenue be in FY 2030?"])
def test_scope_refusals(q):
    assert scope_check(q, None)


@pytest.mark.parametrize("q", ["What was TCS's revenue in FY 2026?", "Compare attrition of the three companies"])
def test_in_scope(q):
    assert scope_check(q, None) is None


SRC = [{"text": "Voluntary attrition was 13.7% for FY 2026. Revenue was ₹2,67,021 crore."}]


def test_grounded_number_kept():
    kept, removed = ground_numbers("Attrition was 13.7% [S1].", SRC)
    assert "13.7" in kept and not removed


def test_indian_and_western_commas_match():
    kept, removed = ground_numbers("Revenue was ₹267,021 crore [S1].", SRC)
    assert not removed


def test_wrong_number_removed():
    kept, removed = ground_numbers("Attrition was 17.3% [S1].", SRC)
    assert removed and "[S1]" not in kept


def test_metrics_verified():
    if not (ROOT / "data/pages.jsonl").exists():
        pytest.skip("run src/ingest.py first")
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "scripts/verify_metrics.py")], capture_output=True)
    assert r.returncode == 0, r.stdout.decode()
