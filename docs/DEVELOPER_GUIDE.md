# Developer guide

**IT Annual Report Analyst** · Author: Sadique

This guide is for people who want to change, extend or debug the code. Read [section 8 of the project documentation](PROJECT_DOCUMENTATION.md#8-high-level-architecture) first for the big picture, then the [generalisation guide](GENERALISATION.md) for corpus files, sector packs, metric extraction and normalisation.

## 1. Repository layout

```
it-annual-report-rag/
├── app.py                    Streamlit user interface (eight tabs, corpus switcher)
├── corpus/                   One YAML file per set of reports (default.yaml, synthetic.yaml, ...)
├── packs/                    Sector packs: metrics, synonyms, peer names (common, it, banking, ...)
├── src/
│   ├── config.py             Loads the corpus (RAG_CORPUS) and packs; paths, chunk size, model names
│   ├── ingest.py             Step 1-2: PDF → page text (glyphs, headers, tables, OCR) → chunks
│   ├── textutil.py           Tokeniser, stop words, stemmer, currency normalising, pack synonyms
│   ├── search_index.py       SparseBM25 (scipy) and VectorStore (FAISS with id filters)
│   ├── build_index.py        Step 3: BM25 index + dense vectors (bge-small or LSA)
│   ├── rerank.py             Cross-encoder or lexical reranker
│   ├── retrieve.py           Step 4: hybrid search with company/year/sector filters, RRF, coverage
│   ├── answer.py             Step 5: scope rules, refusal gates, prompt, verification, extractive mode
│   ├── llm.py                Claude / Ollama / extractive backends and auto-selection
│   ├── extract_metrics.py    Automatic metric extraction with verification and a review list
│   ├── xbrl.py               Reads XBRL facts for the cross-check
│   └── normalize.py          Units, FX, fiscal-year and basis flags before comparing
├── data/                     The default corpus's data_dir
│   ├── pages.jsonl           Extracted text, one row per PDF page (committed)
│   ├── chunks.jsonl          Chunks, one row per chunk (committed)
│   ├── metrics.csv           15 hand-verified chart values with page and quote (they win)
│   ├── metrics_auto.csv      Extracted values with status (written by extract_metrics.py)
│   ├── metrics_review.csv    Candidates that failed verification, with the reason
│   ├── corpora/<name>/       data_dir of other corpora (same files)
│   └── index/                Built indexes (git-ignored, rebuilt by build_index.py)
├── reports/                  The three PDFs (git-ignored, optional)
├── scripts/
│   ├── verify_metrics.py     Proves each curated quote is on its page and contains its value
│   └── try_report.py         Runs the pipeline on any single PDF in a scratch folder
├── eval/
│   ├── questions.json        72 questions with gold pages, split dev / test / holdout
│   ├── sectors/              Per-sector and generated question sets
│   ├── run_eval.py           Evaluation harness (--questions for another set)
│   ├── generate_questions.py Questions built from verified metrics
│   └── eval_extraction.py    Scores metric extraction against known values
├── tests/
│   ├── test_core.py          15 unit tests (text processing, scope, grounding, metrics)
│   ├── test_integration.py   14 integration tests (retrieval, fake LLM, backends, clean clone)
│   ├── test_synthetic.py     Runs the whole pipeline on a fictional company's report
│   ├── test_generalised.py   15 tests for corpus, packs, ingestion, search, extraction, normalising
│   └── fixtures/synthetic/   Three fictional reports (textiles, bank, pharma), answer keys, XBRL
├── docs/                     This documentation
├── .streamlit/config.toml    App theme
├── README.md, REPORT.md      Hackathon deliverables
└── requirements.txt          Pinned dependencies
```

## 2. Development setup

```bash
git clone https://github.com/sadique786/it-annual-report-rag.git && cd it-annual-report-rag
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python src/build_index.py
pytest -q
```

Scripts in `src/` import each other by module name (`from config import ...`). Run them from the repository root as `python src/<name>.py`. The app, tests and evaluation add `src/` to `sys.path` themselves.

## 3. How data flows through the modules

| Step | Command | Reads | Writes |
|---|---|---|---|
| Extract and chunk | `python src/ingest.py` | `reports/*.pdf` | `data/pages.jsonl`, `data/chunks.jsonl` |
| Index | `python src/build_index.py` | `data/chunks.jsonl` | `data/index/*` |
| Extract metrics | `python src/extract_metrics.py [--backend ...] [--company ...] [-v]` | Pages, index, packs, optional XBRL | `data/metrics_auto.csv`, `data/metrics_review.csv` |
| Verify chart values | `python scripts/verify_metrics.py` | `data/metrics.csv`, `data/pages.jsonl` | Report to the console |
| Answer one question | `python src/answer.py "question"` | Index and chunks | Answer to the console |
| Evaluate | `python eval/run_eval.py [backend] [--split ...] [-v]` | `eval/questions.json` | Scores to the console |
| Run the app | `streamlit run app.py` | Everything above | Web UI |

Every command works on the corpus named by `RAG_CORPUS` (default `default`), and reads and writes that corpus's `data_dir`. For example: `RAG_CORPUS=synthetic python src/build_index.py`.

**Rebuild rule.** The BM25 index stores tokens made by `textutil.tokenize()`. If you change `textutil.py` (stop words, stemmer, normalising) or `ingest.py`, run `python src/build_index.py` again. Otherwise the stored tokens and the query tokens won't match.

## 4. Module reference

### `src/config.py`
Loads `corpus/<RAG_CORPUS>.yaml` and the packs its sectors need. Exposes `CORPUS`, `REPORTS` (each with `company`, `legal_name`, `aliases`, `sector`, `fiscal_year`, `period_end`, `basis`, `currency`, `file`, `title`), `COMPANIES`, `ALIASES`, `SECTORS` (company → sector), `PACKS`, `REPORT_YEARS` and all data paths (`PAGES_FILE`, `CHUNKS_FILE`, `INDEX_DIR`, `METRICS_FILE`, `AUTO_METRICS_FILE`, `REVIEW_FILE`, `XBRL_DIR`). `load_corpus(name)` and `load_packs(sectors)` can be called directly.

### `src/ingest.py`
| Function | Purpose |
|---|---|
| `detect_currency_glyphs(texts)` | Finds characters a report's font uses in place of ₹ (a glyph that keeps appearing right before Indian-grouped numbers) |
| `clean(text, glyphs)` / `fix_currency(text, glyphs)` | Remove soft hyphens and odd characters, and turn the detected glyphs into ₹ |
| `strip_running_lines(rows)` | Drops lines repeated on 30% or more of pages (running headers and footers) |
| `rebuild_tables(text)` / `untable(text)` | Turn table rows into sentences such as `Revenue (FY 2026: x; FY 2025: y).`, and back again for quote checks |
| `ocr_page(page)` | Tesseract OCR for a page with under 30 characters of text and an image |
| `extract_pages(reports=None)` | Opens each PDF with pypdfium2 and returns one row per page, with sector, period end and basis |
| `add_printed_labels(rows)` | Finds the printed page number and marks two-page spreads; a number is trusted only when 3 neighbouring pages agree on the offset |
| `chunk_pages(pages)` | 220-word windows with 50-word overlap, never crossing a page |

### `src/textutil.py`
| Name | Purpose |
|---|---|
| `STOP` | Words ignored by search and by the coverage gate, including filler like "main" and "identified" |
| `NORMALISE` | Regex rewrites, for example "US dollars" and "US$" become `usd`, "head count" becomes `headcount` |
| `THESAURUS` | Maps how people ask to how reports write, for example "turnover" to "attrition", "money/earn" to "revenue income" |
| `tokenize(text)` | Lower-case, normalise, remove thousands commas (Indian or Western), drop stop words, stem |
| `expand_query(q)` | Returns the question tokens plus thesaurus synonyms, and a map of synonyms per token |

### `src/build_index.py`
Builds `SparseBM25` (in `search_index.py`; the same scores as rank-bm25, as one scipy sparse matrix) over `company + text` for each chunk, then tries `SentenceTransformer(EMBED_MODEL)`. If that fails (no internet, not installed) it builds an LSA pipeline (TF-IDF with 1-2 grams, then TruncatedSVD with up to 300 dimensions, fewer for small corpora) and records `lsa` in `backend.txt`. Vectors are searched through `VectorStore`, a FAISS inner-product index that can restrict a search to a set of chunk ids.

### `src/retrieve.py`
| Name | Purpose |
|---|---|
| `Retriever.detect_companies(q)` | Finds company names and aliases ("infy", "hcl") in the question; none found means all three |
| `Retriever.search(q, k_single=16, k_multi=6, pool=60, companies=None, years=None, sectors=None)` | Ranks each company's chunks with BM25 and vectors, reranks the top 30 (`rerank.py`), fuses all three with RRF (k=60) and returns hits plus the companies searched |
| `Retriever.coverage(q, hits)` | IDF-weighted share of the question's key terms (or synonyms) found together in the best single chunk |
| `get_retriever()` | Cached singleton, so the indexes load once |

### `src/answer.py`
| Name | Purpose |
|---|---|
| `answer(question, backend=None, companies=None)` | The main entry point; returns an `Answer` |
| `compare(question, backend=None, companies=None)` | Calls `answer` once per company in parallel; returns `{company: Answer}` |
| `scope_check(question, r)` | Gate 0: peer companies from the packs or unknown names, share price or forecast wording, years outside the corpus's range |
| `merge_by_page(hits)` | Joins chunks from the same page into one source and removes the overlap |
| `ground_numbers(text, sources)` | Check B: keeps only sentences that cite a valid source and whose numbers appear in it |
| `_llm_answer(...)` | Builds the `[S#]` prompt, calls the LLM, maps citations back to pages, runs checks A and B |
| `_extractive_answer(...)` | No-LLM mode: picks the best sentences and quotes them with pages |
| `Answer` | Dataclass: `text`, `citations`, `refused`, `mode`, `coverage`, `sources`, `removed` |

### `src/llm.py`
| Name | Purpose |
|---|---|
| `resolve_backend(choice)` | Turns `auto` into `claude` if credentials exist, else `ollama` if it is running, else `extractive` |
| `claude_available()` | True if `ANTHROPIC_API_KEY`/`ANTHROPIC_AUTH_TOKEN` is set or an `ant auth login` profile exists |
| `ollama_available()` | True if Ollama answers on `OLLAMA_HOST` and `OLLAMA_MODEL`, or another size of the same model family, is installed |
| `generate(backend, system, user)` | Sends the prompt; raises `LLMRefusal` if the model refuses |

### Modules added for the generalised version

| Module | Main names |
|---|---|
| `src/search_index.py` | `SparseBM25(docs).get_scores(tokens)`, `VectorStore(vecs).search(qvec, k, ids=None)` |
| `src/rerank.py` | `rerank_scores(question, terms, weights, texts)`, `lexical_scores(...)`, `backend()`; `RAG_RERANK=auto\|cross\|lexical\|off` |
| `src/extract_metrics.py` | `rule_candidates`, `llm_candidates`, `verify`, `xbrl_check`, `extract`, `write`; `year_of(text)` turns "FY 2025-26", "2026-03-31" or "fiscal 2026" into "2026" |
| `src/xbrl.py` | `load_facts(path, period_end)`: `{(tag, period_end): value}`, skipping segment and scenario contexts |
| `src/normalize.py` | `convert(value, unit, target_currency, target_scale, fx)`, `comparable(rows, packs, ...)` → `(table, warnings)`, `period_label(period_end)` |

## 5. Common changes

### Add a company or a new year of reports
1. Put the PDF in the corpus's `reports_dir`.
2. Add an entry under `reports:` in the corpus file (`corpus/default.yaml` or your own). Give its `sector`, `period_end`, `basis` and `currency`.
3. Run `python src/ingest.py`, `python src/build_index.py` and `python src/extract_metrics.py` (with `RAG_CORPUS` set if it isn't the default).
4. Check 🧾 Metrics & review in the app. Copy any value you have checked by hand into `metrics.csv` with its exact quote.
5. Add evaluation questions with gold pages, or generate them with `eval/generate_questions.py`.

Names, aliases, year ranges, refusal wording and colours all follow from the corpus file. No code changes are needed. You can also do all of this from the app's ➕ Add a report tab.

### Add a chart metric
For every company in a sector, add the metric to that sector's pack (`packs/<sector>.yaml`); for every company, add it to `packs/common.yaml`. Give it an `id`, `name`, `kind`, `query`, `match` (and `exclude`), then run `extract_metrics.py`. See [section 4 of the generalisation guide](GENERALISATION.md#4-sector-packs-what-to-measure-in-each-industry).

To pin a value by hand instead:
1. Find the value in the PDF and note the PDF page (the page number your viewer shows).
2. Add a row to the corpus's `metrics.csv` with the `metric_id` and the **exact** quote from that page.
3. Run `python scripts/verify_metrics.py`. Every row must pass.
4. If definitions differ between companies, explain it in the `note` column. The app shows it next to the chart.

### Add a sector
Copy `packs/it.yaml` to `packs/<sector>.yaml`, change `sector`, `label`, `peers`, `synonyms` and `metrics`, and use `sector: <sector>` in the corpus file. Write a few questions in `eval/sectors/<sector>.json`.

### Try the pipeline on any other report
`scripts/try_report.py` runs ingest, indexing and answering on a single PDF in its own folder (`data/trials/<company>/`, git-ignored), without touching the main index:

```bash
python tests/fixtures/synthetic/make_report.py      # builds a fictional company's report + answer key
python scripts/try_report.py tests/fixtures/synthetic/Vellora_AR_FY26.pdf \
    --company Vellora --aliases "vellora textiles" --key tests/fixtures/synthetic/Vellora_answer_key.json -v
python scripts/try_report.py path/to/any_report.pdf --company Acme -q "What was revenue in fiscal 2026?"
```

With `--key` it prints the same scores as `eval/run_eval.py`. `tests/test_synthetic.py` runs it on the synthetic report, so a change that breaks generalisation fails the tests.

### Teach the app a new synonym
Add an entry to `synonyms` in the right pack (`packs/common.yaml` for every sector). Each entry has an `ask` regex for how people ask and `means` for the words reports use. Rebuild the index and run `python eval/run_eval.py --split test` to make sure nothing got worse.

### Use a different local model
`OLLAMA_MODEL=llama3.1:8b streamlit run app.py`. Then measure it with `python eval/run_eval.py ollama`.

### Make refusals stricter or looser
Change `MIN_COVERAGE` in `src/answer.py`. Higher values refuse more often. Check both false refusals and correct refusals in the evaluation before and after.

## 6. Testing

```bash
pytest -q                                        # all 45 tests
pytest -q tests/test_core.py                     # fast unit tests, no index needed
pytest -q -k grounding                           # tests whose name matches
python eval/run_eval.py extractive --split test -v   # per-question output
RAG_CORPUS=synthetic python eval/run_eval.py extractive --questions eval/sectors/banking.json
python eval/eval_extraction.py                   # extraction accuracy against metrics.csv
```

- Integration tests that need the index are skipped if `data/index/bm25.pkl` is missing.
- The LLM path is tested with a fake model (pytest `monkeypatch`), so tests need no API key and no Ollama.
- **Keep the holdout split for final measurement only.** If you tune on it, write a new holdout.

## 7. Coding conventions

- Python 3.10+, standard library first, then third-party, then local imports.
- Each module starts with a docstring that explains *why* it works the way it does.
- Keep functions small and pure where possible. Put logic in `src/`, layout in `app.py`.
- Never hard-code numbers from the reports in code. They belong in `metrics.csv` with a quote.
- Never hard-code company names, sectors or years in code. They belong in a corpus file or a pack.
- Escape any report text before putting it in HTML (`esc()` in `app.py`).
- No secrets in code or in git.

## 8. Debugging tips

| Symptom | Where to look |
|---|---|
| A question is refused that shouldn't be | Expand "Retrieved evidence" in the app. Low coverage means the key words weren't found together: add a synonym or rephrase. |
| The right page isn't retrieved | Run `python -c "import sys; sys.path.insert(0,'src'); from retrieve import get_retriever; [print(h.chunk['page'], h.bm25_rank, h.dense_rank) for h in get_retriever().search('your question')[0]]"` |
| A sentence was removed | Its number wasn't on the cited page, or it had no citation. The yellow note lists it. |
| Numbers don't match the PDF | Run `detect_currency_glyphs` on the report's pages to see what it found; check `clean()` for a new font quirk, then re-ingest. |
| An extracted metric is wrong or missing | `python src/extract_metrics.py --company X -v` prints each accepted value with its page and method, and `metrics_review.csv` says why the others failed. Tighten the pack's `match`/`exclude`, or pin the value in `metrics.csv`. |
| The app shows the wrong corpus | The sidebar lists files in `corpus/`; `RAG_CORPUS` only sets the starting one. |
