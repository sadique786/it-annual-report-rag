# Developer guide

**IT Annual Report Analyst** · Author: Sadique

This guide is for people who want to change, extend or debug the code. Read [section 8 of the project documentation](PROJECT_DOCUMENTATION.md#8-high-level-architecture) first for the big picture.

## 1. Repository layout

```
it-annual-report-rag/
├── app.py                    Streamlit user interface (all five tabs)
├── src/
│   ├── config.py             Report list, paths, chunk size, model names
│   ├── ingest.py             Step 1-2: PDF → page text → page-bounded chunks
│   ├── textutil.py           Tokeniser, stop words, stemmer, currency normalising, thesaurus
│   ├── build_index.py        Step 3: BM25 index + dense vectors (bge-small or LSA)
│   ├── retrieve.py           Step 4: company-aware hybrid search with RRF, coverage score
│   ├── answer.py             Step 5: scope rules, refusal gates, prompt, verification, extractive mode
│   └── llm.py                Claude / Ollama / extractive backends and auto-selection
├── data/
│   ├── pages.jsonl           Extracted text, one row per PDF page (committed)
│   ├── chunks.jsonl          Chunks, one row per chunk (committed)
│   ├── metrics.csv           15 hand-verified chart values with page and quote
│   └── index/                Built indexes (git-ignored, rebuilt by build_index.py)
├── reports/                  The three PDFs (git-ignored, optional)
├── scripts/
│   ├── verify_metrics.py     Proves each chart quote is on its page and contains its value
│   └── try_report.py         Runs the pipeline on any single PDF in a scratch folder
├── eval/
│   ├── questions.json        72 questions with gold pages, split dev / test / holdout
│   └── run_eval.py           Evaluation harness
├── tests/
│   ├── test_core.py          15 unit tests (text processing, scope, grounding, metrics)
│   ├── test_integration.py   14 integration tests (retrieval, fake LLM, backends, clean clone)
│   ├── test_synthetic.py     Runs the whole pipeline on a fictional company's report
│   └── fixtures/synthetic/   Synthetic report generator, PDF and answer key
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
| Verify chart values | `python scripts/verify_metrics.py` | `data/metrics.csv`, `data/pages.jsonl` | Report to the console |
| Answer one question | `python src/answer.py "question"` | Index and chunks | Answer to the console |
| Evaluate | `python eval/run_eval.py [backend] [--split ...] [-v]` | `eval/questions.json` | Scores to the console |
| Run the app | `streamlit run app.py` | Everything above | Web UI |

**Rebuild rule.** The BM25 index stores tokens made by `textutil.tokenize()`. If you change `textutil.py` (stop words, stemmer, normalising) or `ingest.py`, run `python src/build_index.py` again. Otherwise the stored tokens and the query tokens won't match.

## 4. Module reference

### `src/config.py`
Constants only. `REPORTS` is the list of reports: each entry has `company`, `file`, `title` and `fy`. `COMPANIES` is derived from it.

### `src/ingest.py`
| Function | Purpose |
|---|---|
| `clean(text)` | Removes soft hyphens and odd characters, and turns the backtick (Infosys) and `H` before "crore"/"lakh" (TCS) into ₹ |
| `extract_pages()` | Opens each PDF with pypdfium2 and returns one row per page |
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
Builds `BM25Okapi` over `company + text` for each chunk, then tries `SentenceTransformer(EMBED_MODEL)`. If that fails (no internet, not installed) it builds an LSA pipeline (TF-IDF with 1-2 grams, then TruncatedSVD with 300 dimensions) and records `lsa` in `backend.txt`.

### `src/retrieve.py`
| Name | Purpose |
|---|---|
| `Retriever.detect_companies(q)` | Finds company names and aliases ("infy", "hcl") in the question; none found means all three |
| `Retriever.search(q, k_single=16, k_multi=6, pool=60, companies=None)` | Ranks each company's chunks with BM25 and vectors, fuses them with RRF (k=60) and returns hits plus the companies searched |
| `Retriever.coverage(q, hits)` | IDF-weighted share of the question's key terms (or synonyms) found together in the best single chunk |
| `get_retriever()` | Cached singleton, so the indexes load once |

### `src/answer.py`
| Name | Purpose |
|---|---|
| `answer(question, backend=None, companies=None)` | The main entry point; returns an `Answer` |
| `compare(question, backend=None)` | Calls `answer` once per company in parallel; returns `{company: Answer}` |
| `scope_check(question, r)` | Gate 0: other companies, share price or forecast wording, out-of-range years |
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

## 5. Common changes

### Add a company or a new year of reports
1. Put the PDF in `reports/`.
2. Add an entry to `REPORTS` in `src/config.py`.
3. Add its names to `ALIASES` in `src/retrieve.py`, and remove it from `OTHER_COMPANIES` in `src/answer.py` if it is listed there.
4. If the year changes, update `REPORT_YEARS` and the year wording in `SYSTEM_PROMPT` in `src/answer.py`.
5. Run `python src/ingest.py` and `python src/build_index.py`.
6. Add its colour to `COLORS` in `app.py`. Check the new palette for colour-blind safety.
7. Add evaluation questions with gold pages.

### Add a chart metric
1. Find the value in the PDF and note the PDF page (the page number your viewer shows).
2. Add one row per company to `data/metrics.csv`, with the **exact** quote from that page.
3. Run `python scripts/verify_metrics.py`. Every row must pass.
4. If definitions differ between companies, explain it in the `note` column. The app shows it next to the chart.
5. Add a short label for it in the `short` dictionary in `app.py`.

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
Add an entry to `THESAURUS` in `src/textutil.py`, rebuild the index, and run `python eval/run_eval.py --split test` to make sure nothing got worse.

### Use a different local model
`OLLAMA_MODEL=llama3.1:8b streamlit run app.py`. Then measure it with `python eval/run_eval.py ollama`.

### Make refusals stricter or looser
Change `MIN_COVERAGE` in `src/answer.py`. Higher values refuse more often. Check both false refusals and correct refusals in the evaluation before and after.

## 6. Testing

```bash
pytest -q                                        # all 30 tests
pytest -q tests/test_core.py                     # fast unit tests, no index needed
pytest -q -k grounding                           # tests whose name matches
python eval/run_eval.py extractive --split test -v   # per-question output
```

- Integration tests that need the index are skipped if `data/index/bm25.pkl` is missing.
- The LLM path is tested with a fake model (pytest `monkeypatch`), so tests need no API key and no Ollama.
- **Keep the holdout split for final measurement only.** If you tune on it, write a new holdout.

## 7. Coding conventions

- Python 3.10+, standard library first, then third-party, then local imports.
- Each module starts with a docstring that explains *why* it works the way it does.
- Keep functions small and pure where possible. Put logic in `src/`, layout in `app.py`.
- Never hard-code numbers from the reports in code. They belong in `data/metrics.csv` with a quote.
- Escape any report text before putting it in HTML (`esc()` in `app.py`).
- No secrets in code or in git.

## 8. Debugging tips

| Symptom | Where to look |
|---|---|
| A question is refused that shouldn't be | Expand "Retrieved evidence" in the app. Low coverage means the key words weren't found together: add a synonym or rephrase. |
| The right page isn't retrieved | Run `python -c "import sys; sys.path.insert(0,'src'); from retrieve import get_retriever; [print(h.chunk['page'], h.bm25_rank, h.dense_rank) for h in get_retriever().search('your question')[0]]"` |
| A sentence was removed | Its number wasn't on the cited page, or it had no citation. The yellow note lists it. |
| Numbers don't match the PDF | Check `clean()` in `ingest.py` for a new font quirk, then re-ingest. |
