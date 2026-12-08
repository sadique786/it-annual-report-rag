"""Evaluation: retrieval page-hit rate and refusal accuracy.

page-hit@k  = share of answerable questions where at least one gold page is
              among the retrieved chunks (does retrieval find the evidence?)
cite-hit    = share where a gold page is among the answer's citations
refusal acc = share of unanswerable questions that got 'Not found'
false refusals = answerable questions we wrongly refused

Author: Sadique
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from answer import answer  # noqa: E402

BACKEND = sys.argv[1] if len(sys.argv) > 1 else None   # auto | claude | ollama | extractive
qs = json.load(open(Path(__file__).parent / "questions.json"))
hit = cite = n_ans = refuse_ok = n_un = false_ref = 0
for item in qs:
    a = answer(item["q"], backend=BACKEND)
    if item["answerable"]:
        n_ans += 1
        gold = {(item["company"], p) for p in item["gold_pages"]}
        h = any((s["company"], s["page"]) in gold for s in a.sources)
        c = any((x["company"], x["page"]) in gold for x in a.citations)
        hit += h; cite += c; false_ref += a.refused
        print(f"{'OK ' if c else ('RET' if h else 'MISS')} {item['q'][:70]:70} "
              f"cites={[x['page'] for x in a.citations]} mode={a.mode}")
    else:
        n_un += 1
        refuse_ok += a.refused
        print(f"{'OK ' if a.refused else 'FAIL'} {item['q'][:70]:70} refused={a.refused} cov={a.coverage:.2f}")
print(f"\npage-hit@retrieval {hit}/{n_ans} | citation-hit {cite}/{n_ans} | "
      f"false refusals {false_ref}/{n_ans} | refusal accuracy {refuse_ok}/{n_un}")
