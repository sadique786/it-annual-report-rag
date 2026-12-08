"""Generate evaluation questions from VERIFIED metrics, so every new corpus
or sector gets measured automatically instead of assumed.

For each verified value (curated metrics.csv first, then metrics_auto.csv)
it writes a question such as "What was Zenara's R&D spend in 2025?" with the
expected value (in the formats a report might print it) and the gold page.
It also adds unanswerable questions built from the same templates (a year
the reports don't cover, a company the corpus doesn't hold).

    RAG_CORPUS=synthetic python eval/generate_questions.py > eval/sectors/generated_synthetic.json
    RAG_CORPUS=synthetic python eval/run_eval.py extractive --questions eval/sectors/generated_synthetic.json

Author: Sadique
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from config import AUTO_METRICS_FILE, COMPANIES, METRICS_FILE, PACKS, REPORT_YEARS  # noqa: E402
from extract_metrics import year_of  # noqa: E402

NAMES = {m["id"]: m["name"] for p in PACKS.values() for m in p.get("metrics", [])}


def formats(v: float):
    """'1284.6' -> ['1284.6', '1,284.6']; 584519 -> ['584519', '584,519', '5,84,519']."""
    s = f"{v:.10g}"
    out = {s}
    ip, _, dp = s.partition(".")
    if len(ip) > 3:
        west = f"{int(ip):,}"
        ind = ip[-3:]
        rest = ip[:-3]
        while rest:
            ind, rest = rest[-2:] + "," + ind, rest[:-2]
        out |= {west + ("." + dp if dp else ""), ind + ("." + dp if dp else "")}
    return sorted(out)


def rows():
    seen = set()
    for f, status_ok in ((METRICS_FILE, None), (AUTO_METRICS_FILE, ("verified", "verified+xbrl"))):
        if not f.exists():
            continue
        for r in csv.DictReader(open(f)):
            if status_ok and r.get("status") not in status_ok:
                continue
            key = (r["company"], r.get("metric_id"), year_of(r.get("period") or r.get("fiscal_year")))
            if key in seen or not r.get("metric_id"):
                continue
            seen.add(key)
            yield r, key[2]


if __name__ == "__main__":
    qs = []
    for r, year in rows():
        name = NAMES.get(r["metric_id"], r.get("metric", r["metric_id"]))
        qs.append({"q": f"What was {r['company']}'s {name.lower()} in {year}?", "company": r["company"],
                   "gold_pages": [int(r["page"])], "expected": formats(float(r["value"])),
                   "answerable": True, "split": "generated"})
    for c in COMPANIES[:3]:
        qs.append({"q": f"What was {c}'s revenue in {REPORT_YEARS[0] - 6}?", "company": c, "answerable": False,
                   "split": "generated"})
        qs.append({"q": f"What will {c}'s profit be in {REPORT_YEARS[1] + 3}?", "company": c, "answerable": False,
                   "split": "generated"})
    json.dump(qs, sys.stdout, indent=1, ensure_ascii=False)
    print(f"\n{len(qs)} questions", file=sys.stderr)
