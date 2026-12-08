"""Evaluation harness.

    python eval/run_eval.py [backend] [--split dev|test|all] [-v]
    backend: auto | claude | ollama | extractive   (default auto)

Questions are split into three sets:
  DEV     - used while building and tuning (optimistic by construction)
  TEST    - paraphrases and trick questions; its baseline failures guided iteration-3
            fixes, so it is no longer fully independent
  HOLDOUT - written and frozen BEFORE iteration-3 changes, run only once at the end.
            This is the honest number to quote.

Metrics on answerable questions
  retrieval-hit : a gold page is among retrieved chunks (did search find it?)
  citation-hit  : a gold page is among the answer's citations
  answer-correct: the expected value appears in the answer text
  false-refusal : answered "not found" although the answer exists
Metric on unanswerable questions
  correct-refusal: answered "not found"

Author: Sadique
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from answer import answer  # noqa: E402
import llm  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("backend", nargs="?", default=None)
ap.add_argument("--split", default="all", help="dev | test | holdout | all, or a sector name for eval/sectors/*.json")
ap.add_argument("--questions", default=str(Path(__file__).parent / "questions.json"),
                help="question file; use eval/sectors/<sector>.json with RAG_CORPUS=synthetic")
ap.add_argument("-v", "--verbose", action="store_true")
args = ap.parse_args()
backend = llm.resolve_backend(args.backend)
print(f"backend: {llm.describe(backend)}\n")


def norm(s):
    return s.lower().replace(",", "").replace(" ", "")


qs = [q for q in json.load(open(args.questions))
      if args.split == "all" or q.get("split", "all") == args.split]
stats = {}
t0 = time.time()
for item in qs:
    s = stats.setdefault(item.get("split", "all"), {k: 0 for k in
                         ["ans", "ret", "cite", "correct", "false_ref", "un", "ref_ok"]})
    a = answer(item["q"], backend=backend)
    if item["answerable"]:
        s["ans"] += 1
        gold = {(item["company"], p) for p in item["gold_pages"]}
        ret = any((c["company"], c["page"]) in gold for c in a.sources)
        cite = any((c["company"], c["page"]) in gold for c in a.citations)
        corr = not a.refused and any(norm(e) in norm(a.text) for e in item["expected"])
        s["ret"] += ret; s["cite"] += cite; s["correct"] += corr; s["false_ref"] += a.refused
        tag = "OK  " if corr and cite else ("REF!" if a.refused else "MISS")
        print(f"[{item.get('split', 'all')}] {tag} {item['q'][:66]:66} cites={[c['page'] for c in a.citations]}")
    else:
        s["un"] += 1
        s["ref_ok"] += a.refused
        print(f"[{item.get('split', 'all')}] {'OK  ' if a.refused else 'FAIL'} {item['q'][:66]:66} "
              f"{'refused' if a.refused else 'ANSWERED'}")
    if args.verbose:
        print("      ", a.text[:300].replace("\n", " "))

print(f"\n{'split':6} {'retrieval':>10} {'citation':>10} {'correct':>10} {'false-ref':>10} {'refusals':>10}")
for split, s in sorted(stats.items()):
    n, u = max(s["ans"], 1), max(s["un"], 1)
    print(f"{split:6} {s['ret']:>4}/{s['ans']:<5} {s['cite']:>4}/{s['ans']:<5} {s['correct']:>4}/{s['ans']:<5} "
          f"{s['false_ref']:>4}/{s['ans']:<5} {s['ref_ok']:>4}/{s['un']:<5}")
print(f"\n{len(qs)} questions in {time.time() - t0:.0f}s")
