"""Score automatic metric extraction against known answers.

Truth comes from the hand-curated metrics.csv of the active corpus (every
row there is verified), or from an answer key with "metric_id" entries.

    python src/extract_metrics.py --backend extractive
    python eval/eval_extraction.py

Author: Sadique
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from config import AUTO_METRICS_FILE, METRICS_FILE  # noqa: E402
from extract_metrics import year_of  # noqa: E402


def score(truth_rows, auto_rows, verbose=True):
    hit = miss = wrong = 0
    for t in truth_rows:
        y = year_of(t.get("period") or t.get("fiscal_year"))
        got = [a for a in auto_rows if a["company"] == t["company"] and a["metric_id"] == t["metric_id"]
               and a["period"] == y]
        v = float(t["value"])
        if not got:
            miss += 1
            tag = "MISSING"
        elif abs(float(got[0]["value"]) - v) <= 1e-6 * max(1, abs(v)):
            hit += 1
            tag = "OK"
        else:
            wrong += 1
            tag = f"WRONG got {float(got[0]['value']):,} (p.{got[0]['page']})"
        if verbose:
            print(f"{tag:28} {t['company']:10} {t['metric_id']:18} truth {v:,}")
    n = max(hit + miss + wrong, 1)
    print(f"\ncorrect {hit}/{n}   wrong {wrong}/{n}   missing {miss}/{n}")
    return hit, wrong, miss


if __name__ == "__main__":
    truth = Path(sys.argv[1]) if len(sys.argv) > 1 else METRICS_FILE
    score(list(csv.DictReader(open(truth))), list(csv.DictReader(open(AUTO_METRICS_FILE))))
