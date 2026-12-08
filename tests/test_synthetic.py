"""Generalisation test: run the full pipeline on a synthetic report of a
fictional, non-IT company (tests/fixtures/synthetic/) in its own workspace.

Author: Sadique
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests/fixtures/synthetic"


def test_pipeline_runs_on_an_unseen_report():
    out = subprocess.run(
        [sys.executable, "scripts/try_report.py", str(FIX / "Vellora_AR_FY26.pdf"),
         "--company", "Vellora", "--aliases", "vellora textiles", "--key", str(FIX / "Vellora_answer_key.json")],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr[-2000:]
    got = {k: (int(a), int(b)) for k, a, b in re.findall(r"^([a-z ]+?)\s+(\d+)/(\d+)$", out.stdout, re.M)}
    assert got["retrieval hit"][0] >= 15            # 16/16 when written
    assert got["correct refusals"] == (5, 5)        # every unanswerable question refused
    assert got["false refusals"][0] <= 3
