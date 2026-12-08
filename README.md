# IT Annual Report Analyst: TCS vs Infosys vs HCLTech

**Author: Sadique** · HCLTech AI Hackathon, NIT Kurukshetra · Use Case 2: IT Companies in India

A retrieval-augmented generation (RAG) system that compares the FY2025-26 annual reports of three NSE-listed IT companies. It covers both requirements in the brief:

- **R1, comparison chart.** Revenue, revenue growth, operating margin, employees and voluntary attrition for the three companies. Every bar carries the report page it came from, and a script proves each value is on that page.
- **R2, grounded Q&A.** Ask a question in plain English. The answer cites company, report and page, or says **"Not found in the reports."**

![Dashboard](docs/screenshots/redesign_dash.png)

> **Generalised version.** The same pipeline also works for any companies, sectors and years. Corpus files list the reports. Sector packs cover IT, banking, pharma and manufacturing. Metrics are extracted automatically with proof, values are normalised for currency and fiscal year, and the app adds trends, peer groups and an upload tab. Start with the [generalisation guide](docs/GENERALISATION.md), or try it with `RAG_CORPUS=synthetic` (three fictional companies).

## Documentation

| | |
|---|---|
| 📘 [Project documentation](docs/PROJECT_DOCUMENTATION.md) | Problem statement, objectives, requirements, architecture, evaluation criteria, roadmap, learning resources, student guidelines |
| 🚀 [User guide](docs/USER_GUIDE.md) | Install, run and use every tab, with screenshots and a demo script |
| 🌐 [Generalisation guide](docs/GENERALISATION.md) | Any company or sector: corpus files, sector packs, automatic metric extraction with proof, normalisation, FAISS and reranking, trends and upload, sector evaluation |
| 🛠️ [Developer guide](docs/DEVELOPER_GUIDE.md) | Code layout, module reference, how to add a company, metric or sector, testing |
| 🩺 [Troubleshooting and FAQ](docs/TROUBLESHOOTING.md) | Common errors and their fixes |
| 🤝 [Contributing](CONTRIBUTING.md) · 📜 [Changelog](CHANGELOG.md) | How to propose changes; what changed in each iteration |

## Run steps

Tested with Python 3.13 on macOS (Apple silicon) and Linux. Python 3.10 or newer is required.

```bash
git clone https://github.com/sadique786/it-annual-report-rag.git && cd it-annual-report-rag
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1-2. OPTIONAL on a fresh clone: the PDFs are not in git (≈41 MB), but the extracted
#      text IS (data/pages.jsonl, data/chunks.jsonl), so you can skip straight to step 3.
#      To re-extract, download the PDFs listed in the source register into reports/
#      (file names as in src/config.py), then:
python src/ingest.py                 # without PDFs it just tells you to skip it
# 3. Build the BM25 + vector indexes (≈1-3 min; downloads bge-small on first run,
#    falls back to LSA automatically if offline)
python src/build_index.py
# 4. Check every hand-verified chart value against its page, then extract the rest with proof
python scripts/verify_metrics.py
python src/extract_metrics.py        # writes data/metrics_auto.csv + data/metrics_review.csv
# 5. (optional) Pick an answer engine; without one the app gives extractive answers
#    a) Local LLM, fully offline (no key): install Ollama from https://ollama.com, then
ollama pull qwen2.5:7b-instruct      # ~4.7 GB; or qwen2.5:3b-instruct (~1.9 GB) - the app
                                     # uses whichever qwen2.5 size is installed
#    b) Claude (cloud):
ant auth login            # or: export ANTHROPIC_API_KEY=...
#    Choose in the app sidebar; RAG_LLM=auto|claude|ollama|extractive sets the sidebar default
# 6. Launch
streamlit run app.py
# Evaluate retrieval, citations and refusals
python eval/run_eval.py            # add: ollama | claude | extractive, --split holdout
pytest -q                          # 45 unit + integration tests

# Another corpus (any command above works the same way), e.g. three fictional companies
# in three sectors. OCR of scanned pages needs: brew install tesseract (or apt install tesseract-ocr)
RAG_CORPUS=synthetic python src/ingest.py && RAG_CORPUS=synthetic python src/build_index.py
RAG_CORPUS=synthetic python src/extract_metrics.py && RAG_CORPUS=synthetic streamlit run app.py
```

Command-line Q&A: `RAG_LLM=ollama python src/answer.py "What was TCS's operating margin?"`

## Features

| Tab | What it does | Requirement |
|---|---|---|
| 📈 Dashboard | KPI tiles per company, five metrics side by side with the source page under every bar, and a derived revenue-per-employee chart that shows its formula and both source pages | Bonus |
| 📊 Compare a metric | One metric, with the full traceability table (value, unit, FY, page, exact quote, definition notes) | R1 |
| 💬 Ask the reports | Free-text question → answer with company, report and page citations, or "Not found in the reports." | R2 |
| 📉 Trends | Every period the reports disclose, on a true year axis | Bonus |
| 🆚 Compare companies | Runs the same question once per company, so each column gets its own evidence, citations and refusal | Bonus |
| 🧾 Metrics & review | Every chart value with how it was verified, plus rejected candidates and why | Bonus |
| ➕ Add a report | Upload any annual report PDF; it is read, indexed and its metrics extracted with proof | Bonus |
| Sidebar | Switch corpus, sector, peer group and highlighted company; switch between Claude, a local LLM (Ollama) and extractive mode | Bonus |

### Local LLM (Ollama)

`src/llm.py` calls Ollama's REST API (`POST /api/chat` on `localhost:11434`). It uses temperature 0 so answers are repeatable, and `num_ctx` 8192 because Ollama's default context window is too small for about 16 retrieved chunks. Without that, evidence would be cut off silently. Small local models follow the "cite every sentence" rule less reliably than Claude, so the citation validator turns any uncited answer into a refusal. Expect a few more refusals and no made-up answers. Run `python eval/run_eval.py ollama` to measure it on your machine.

## How it works

```
PDF ──► page text ──► page-tagged chunks ──► BM25 index ─┐
          (ingest.py)    (220 words, 50 overlap)          ├─► RRF fusion ─► refusal gate ─► Claude with [S#] sources ─► citation check ─► answer + pages
                                           └─► vectors ───┘   (retrieve.py)   (answer.py)
data/metrics.csv (value, page, exact quote) ──► verify_metrics.py ──► Plotly chart (app.py)
```

| Step | File | Concept |
|---|---|---|
| Extraction | `src/ingest.py` | Read one page at a time so every piece of text keeps its page number. Fixes the font quirks that print the rupee sign as `` ` `` (Infosys) or `H` (TCS). |
| Chunking | `src/ingest.py` | Overlapping 220-word windows that never cross a page, so each chunk cites exactly one page. |
| Lexical index | `src/build_index.py` | BM25 rewards rare query words. Good for numbers, acronyms and names. |
| Semantic index | `src/build_index.py` | `bge-small-en-v1.5` embeddings, or LSA (TF-IDF + SVD) when offline. Matches meaning ("staff turnover" finds "attrition"). |
| Hybrid retrieval | `src/retrieve.py` | Company-aware filtering plus Reciprocal Rank Fusion of the two rankings. |
| Query expansion | `src/textutil.py` | Light stemming plus a small domain thesaurus maps how people ask ("staff turnover", "who audits", "how much money") to how reports write ("attrition", "statutory auditor", "revenue"). |
| Refusals | `src/answer.py` | Gate 0: scope rules (other companies, share prices, advice, forecasts, years outside the reports). Gate 1: the key terms, or their synonyms, must appear together in one passage. Gate 2: the LLM's NOT_FOUND. In no-LLM mode there's also a sentence-level gate. |
| Verification | `src/answer.py` | Check A: every `[S#]` must be a source we sent. Check B (**per-sentence grounding**): every factual sentence needs its own valid citation, and every number in it must appear on the page it cites. Failing sentences are removed and shown to the user; if none survive, the system refuses. *Limitation:* this proves a number is on the cited page, not that it belongs to the metric the sentence names. |
| Generation | `src/answer.py`, `src/llm.py` | Claude or a local Ollama model answers only from numbered sources. `[S#]` markers are mapped back to company and page. |
| Fallback | `src/answer.py` | Without an LLM, the answer is the top-scoring sentences quoted verbatim with pages (brief, Assumption 3). |
| Chart | `app.py`, `data/metrics.csv` | Hand-picked values, each with an exact quote that is checked by `scripts/verify_metrics.py`. |

**Page numbers.** Citations give the PDF page (what your PDF viewer shows) and, where it can be detected reliably, the printed page number: "TCS p.41 (printed 70)". A printed number is accepted only when its offset from the PDF page agrees with at least three neighbouring pages. Two-page spreads get no printed number. Chunks from the same page are merged, so each page is cited once.

## Comparability notes (R1)

- All three reports cover **FY2025-26** (1 Apr 2025 to 31 Mar 2026), consolidated, under Ind AS. The source files are named `*_FY25.pdf`, but each one's cover says 2025-26.
- **Operating margin is not defined identically.** TCS reports operating income ÷ revenue (25.0%). The Infosys figure (20.3%) comes from its key-ratio table, consolidated column. HCLTech's figure is EBIT margin (17.2%) **excluding** a one-time ₹956 crore New Labour Codes impact.
- Attrition is voluntary IT-services attrition for all three. TCS and HCLTech give it on a last-twelve-months basis. Infosys's figure comes from its BRSR turnover table (Total column).

## Evaluation (eval/run_eval.py)

72 questions in `eval/questions.json`, in three splits:
- **dev** (22): used while building. Its numbers are optimistic by construction.
- **test** (32): paraphrases and trick questions. Their baseline failures guided iteration 3, so this split is no longer independent.
- **holdout** (18): written and frozen *before* iteration 3, then run once at the end. **This is the honest number.**

Answer correctness means the expected value appears in the answer. Extractive mode (no LLM), before → after iteration 3:

| Split | Retrieval hit | Citation hit | Answer correct | False refusals | Correct refusals |
|---|---|---|---|---|---|
| holdout | 10 → **11** / 12 | 5 → **6** / 12 | 6 → **7** / 12 | 2 → **1** / 12 | 6 → **6** / 6 |
| test | 13 → **17** / 20 | 8 → **10** / 20 | 6 → **9** / 20 | 6 → **0** / 20 | 8 → **11** / 12 |
| dev | 16 → 16 / 16 | 15 → 13 / 16 | 11 → 10 / 16 | 0 → 0 / 16 | 6 → 6 / 6 |

What the numbers show:
- Retrieval finds the right page for about 90% of unseen questions, and refusals stay strong.
- Extractive answer quality is the bottleneck, because picking the best sentence without an LLM is hard. With an LLM, the correct page is in its context for 11 of 12 holdout questions. Measure that with `python eval/run_eval.py ollama --split holdout`.
- The dev split dipped slightly (2 citations). That's the trade-off of broader synonym matching, and we accept it in exchange for 6 fewer false refusals on unseen paraphrases.

## Source register

| Company | Title | Fiscal year | URL | Download date |
|---|---|---|---|---|
| TCS | Integrated Annual Report 2025-26 (cover letter to NSE/BSE dated 15-May-2026) | FY2025-26 | IR: https://www.tcs.com/investor-relations · NSE: https://www.nseindia.com/get-quotes/equity?symbol=TCS (Corporate filings → Annual reports) | _fill in_ |
| Infosys | Integrated Annual Report 2025-26, revised (letter dated 30-May-2026) | FY2025-26 | IR: https://www.infosys.com/investors.html · NSE: https://www.nseindia.com/get-quotes/equity?symbol=INFY | _fill in_ |
| HCLTech | Integrated Annual Report 2025-26 (letter dated 20-Jul-2026) | FY2025-26 | IR: https://www.hcltech.com/investors · NSE: https://www.nseindia.com/get-quotes/equity?symbol=HCLTECH | _fill in_ |

_Replace the IR links with the exact PDF URLs you downloaded from, and fill in the dates. File names stay as in `src/config.py`._

## Record of failed attempts

1. **Downloading the embedding model failed.** HuggingFace was blocked in the build sandbox, so `build_index.py` now falls back to LSA (TF-IDF + SVD). The pipeline still runs offline.
2. **Rupee signs were garbled.** The Infosys font produces `` ` `` and the TCS font produces `H` (as in "H crore"). Numbers didn't match until `clean()` normalised both to ₹.
3. **File names said FY25, but the content is FY2025-26.** We caught this on day one by reading each cover page, and we label reports by what they say about themselves.
4. **The first refusal gate was too lenient.** It measured question-word coverage across *all* retrieved text combined, so questions like "employees of Wipro" passed. It now uses IDF-weighted coverage within the *single best* chunk, plus explicit scope rules from the brief.
5. **Retrieving 4 chunks per company missed the gold page for 3 of 12 questions.** Single-company questions now retrieve 16 chunks, which finds 12 of 12.
6. **"US dollars" didn't match "US$".** The tokenizer now normalises currency words and symbols.
7. **"What are the main risks identified by the company?" was wrongly refused for all three companies.** Filler words like "main" and "identified" counted as key terms in the coverage gate. We added them to the stop-word list. False refusals stayed at 0/12, and citation-hit rose from 9/12 to 11/12.
8. **A Claude API key and the Ollama model download weren't available in the build sandbox.** We tested the Ollama code path against a mock server that mimics `/api/chat`, covering a cited answer, an uncited answer (refused) and NOT_FOUND (refused). Re-run the eval on a real model.
9. **Paraphrases were refused, and dates were ignored (iteration 3 stress test).** "Staff turnover", "how much money did HCLTech make" and "who audits TCS" were refused, while "TCS revenue in 2019" got an unrelated quote. We added the thesaurus, consistent stemming ("approve" and "approved" had been stemmed differently, which broke one question), a years-in-scope rule and a sentence-level gate. False refusals on the test split fell from 6 to 0.
10. **A stemming bug.** "approve" became `approve` but "approved" became `approv`, so the two never matched. The fix also drops a trailing "e". A unit test now guards it.
11. **An external code review (iteration 4) found six gaps, all fixed with tests.** (a) A sentence with *no* citation could slip through if another sentence was cited; now every factual sentence needs its own citation. (b) "Compare Wipro and TCS" wasn't refused because TCS was also named. (c) The sidebar ignored `RAG_LLM`. (d) `ant auth login` profiles weren't detected. (e) A fresh clone failed at `ingest.py` because the PDFs aren't in git. (f) "money" had no synonym.
12. **Generalising broke things we had tuned for three reports (generalised version).** A date like "2026-03-31" was parsed as the year 2003. Unit detection produced "INR croreore". Rebuilding tables as sentences mangled some prose lines and made short table rows win extractive answers. Greedy `.*` patterns in sector packs grabbed numbers from the wrong clause. Each now has a fix and a test: ISO dates are parsed first, scale words are matched whole, prose lines are left alone, table rows are down-weighted in extractive mode, and patterns are lazy and bounded.
13. **The trends chart squashed every point into one year.** On a category axis, Plotly read a label positioned at "2026" as category number 2026. The chart now uses a numeric year axis, which also keeps uneven gaps (2022 to 2025) honest.

## Team contributions

- **Sadique**: _three sentences on what you built, e.g. designed the RAG pipeline, built ingestion and retrieval, and ran the evaluation._
- _Member 2_: _three sentences._
- _Member 3_: _three sentences._

## AI assistance disclosure

Claude (an AI coding assistant) helped scaffold the code and explain the concepts. Every chart value was verified by `scripts/verify_metrics.py` against the extracted page text, and answer quality was checked with `eval/run_eval.py`.
