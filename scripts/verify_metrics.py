"""Traceability check for the chart: every metric's quote must literally
appear on the page it claims to come from, and the number in the quote must
match the value we chart.  Run it after any edit to data/metrics.csv.

Author: Sadique
"""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from config import METRICS_FILE, PAGES_FILE  # noqa: E402
from ingest import untable  # noqa: E402


def norm(s):
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip().lower()


def digits(s):
    return re.sub(r"[^\d.]", "", s)


def main():
    pages = {(p["company"], p["page"]): norm(p["text"]) + "\n" + norm(untable(p["text"]))
             for p in map(json.loads, open(PAGES_FILE))}
    ok = True
    for row in csv.DictReader(open(METRICS_FILE)):
        page_text = pages.get((row["company"], int(row["page"])), "")
        found = norm(row["quote"]) in page_text
        v = row["value"]
        nums = [digits(n) for n in re.findall(r"[\d,]+(?:\.\d+)?", row["quote"])]
        val_ok = any(n.rstrip(".") and float(n) == float(v) for n in nums if n.replace(".", "").isdigit())
        status = "OK " if found and val_ok else "FAIL"
        ok &= found and val_ok
        print(f"{status} {row['company']:8} {row['metric'][:38]:38} {v:>8} p.{row['page']:>3}"
              f"  quote_on_page={found} value_in_quote={val_ok}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
