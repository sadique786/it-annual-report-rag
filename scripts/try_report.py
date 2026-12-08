"""Run the whole pipeline on ANY annual report PDF, in its own workspace,
without touching the main TCS / Infosys / HCLTech index.

    python scripts/try_report.py tests/fixtures/synthetic/Vellora_AR_FY26.pdf \
        --company Vellora --aliases "vellora,vellora textiles" \
        --title "Vellora Textiles Integrated Annual Report 2025-26" --fy FY2025-26 \
        --key tests/fixtures/synthetic/Vellora_answer_key.json

    # or ask your own questions
    python scripts/try_report.py some_report.pdf --company Acme -q "What was revenue?"

It writes a one-report corpus file in a scratch folder (data/trials/<company>/)
and points RAG_CORPUS at it before the other modules are imported, then running ingest -> build_index ->
answer exactly as the app does. With --key it scores the answers against an
answer key (same metrics as eval/run_eval.py).

This is the first step towards a generalised, config-driven corpus.
Author: Sadique
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

ap = argparse.ArgumentParser()
ap.add_argument("pdf")
ap.add_argument("--company", required=True)
ap.add_argument("--aliases", default="", help="comma-separated extra names, e.g. 'acme,acme corp'")
ap.add_argument("--title", default=None)
ap.add_argument("--fy", default="FY2025-26")
ap.add_argument("--period-end", default="2026-03-31")
ap.add_argument("--sector", default="common", help="it | banking | pharma | manufacturing | common")
ap.add_argument("--key", help="answer key JSON (see tests/fixtures/synthetic/Vellora_answer_key.json)")
ap.add_argument("-q", "--question", action="append", default=[])
ap.add_argument("--backend", default="extractive", help="extractive | ollama | claude | auto")
ap.add_argument("-v", "--verbose", action="store_true")
args = ap.parse_args()

# ---- 1. write a one-report corpus file and point config at it (before other imports)
import os  # noqa: E402

import yaml  # noqa: E402

work = ROOT / "data" / "trials" / args.company
if work.exists():
    shutil.rmtree(work)
(work / "reports").mkdir(parents=True)
pdf = Path(args.pdf).resolve()
shutil.copy(pdf, work / "reports" / pdf.name)
spec = {"name": f"Trial: {args.company}", "data_dir": str(work.relative_to(ROOT)),
        "reports_dir": str((work / "reports").relative_to(ROOT)),
        "reports": [{"company": args.company, "file": pdf.name, "sector": args.sector,
                     "aliases": [a.strip().lower() for a in args.aliases.split(",") if a.strip()],
                     "title": args.title or f"{args.company} Annual Report", "fiscal_year": args.fy,
                     "period_end": args.period_end}]}
(work / "corpus.yaml").write_text(yaml.safe_dump(spec, sort_keys=False))
os.environ["RAG_CORPUS"] = str(work / "corpus.yaml")

import answer as A  # noqa: E402
import build_index  # noqa: E402
import ingest  # noqa: E402

# ---- 2. ingest + index
pages = ingest.extract_pages()
chunks = ingest.chunk_pages(pages)
build_index.main()
labelled = sum(p["printed"] is not None for p in pages)
print(f"\n{len(pages)} pages, {len(chunks)} chunks, printed page number detected on {labelled} pages\n")

# ---- 3. answer
items = [{"q": q, "answerable": None} for q in args.question]
if args.key:
    items += json.loads(Path(args.key).read_text())

score = {"n_ans": 0, "retrieval": 0, "citation": 0, "correct": 0, "false_ref": 0, "n_un": 0, "refused": 0}
for it in items:
    a = A.answer(it["q"], backend=args.backend)
    cited = {c["page"] for c in a.citations}
    retrieved = {s["page"] for s in a.sources}
    mark = ""
    if it["answerable"] is True:
        gold = set(it["gold_pages"])
        ok = any(e.lower().replace(",", "") in a.text.lower().replace(",", "") for e in it["expected"])
        score["n_ans"] += 1
        score["retrieval"] += bool(gold & retrieved)
        score["citation"] += bool(gold & cited)
        score["correct"] += ok and not a.refused
        score["false_ref"] += a.refused
        mark = ("REFUSED " if a.refused else ("OK      " if ok else "WRONG   ")) + f"[{it.get('where', '')}]"
    elif it["answerable"] is False:
        score["n_un"] += 1
        score["refused"] += a.refused
        mark = "REFUSED " if a.refused else "ANSWERED"
    print(f"{mark:22} {it['q']}")
    if args.verbose or it["answerable"] is None:
        print("    " + a.text.replace("\n", "\n    ")[:600] + "\n")

if score["n_ans"] or score["n_un"]:
    n = score["n_ans"]
    print(f"\nbackend: {args.backend}")
    print(f"retrieval hit   {score['retrieval']}/{n}")
    print(f"citation hit    {score['citation']}/{n}")
    print(f"answer correct  {score['correct']}/{n}")
    print(f"false refusals  {score['false_ref']}/{n}")
    print(f"correct refusals {score['refused']}/{score['n_un']}")
