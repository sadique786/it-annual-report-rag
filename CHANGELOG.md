# Changelog

All notable changes to **IT Annual Report Analyst** (author: Sadique). Each iteration is one commit on `main`.

## Generalised version (branch `generalized`)
- **Corpus files** (`corpus/*.yaml`, `RAG_CORPUS`) replace the hard-coded report list. Names, aliases, year ranges, refusal wording and colours follow from them.
- **Sector packs** (`packs/*.yaml`) for IT, banking, pharma, manufacturing and common metrics, with each sector's synonyms and peer names.
- **Automatic metric extraction with proof** (`src/extract_metrics.py`): a rule extractor plus an optional LLM extractor. A value is kept only if its quote is on the cited page and contains the number. Optional XBRL cross-check (`src/xbrl.py`). Failures go to a review list. Hand-verified rows win.
- **Normalisation** (`src/normalize.py`): unit scales, currency conversion at a stated rate, and warnings for different fiscal-year ends, mixed consolidated and standalone figures, and definitions that vary.
- **Ingestion:** generic currency-glyph detection, running header and footer removal, table rows rebuilt as sentences, OCR for scanned pages.
- **Search:** scipy sparse BM25, a FAISS vector index with company, year and sector filters, and a cross-encoder or lexical reranker.
- **App:** corpus switcher, sector and peer-group filters, highlight one company, Trends, Metrics & review and Add a report tabs, and small multiples above eight companies.
- **Evaluation:** per-sector question sets, questions generated from verified metrics, and an extraction scorer. Two more synthetic reports: a bank with standalone figures, and a pharma company that reports in USD on a December year-end with a scanned page.
- 45 tests. New guide: `docs/GENERALISATION.md`.

## Generalisation test
- Synthetic annual report of a fictional textile company, with a 21-question answer key (`tests/fixtures/synthetic/`).
- `scripts/try_report.py` runs the pipeline on any PDF in its own scratch folder.
- The LSA fallback now works on small corpora (it previously asked for 300 dimensions from a 14-chunk report and would have crashed).
- `tests/test_synthetic.py` (30 tests in total).

## Iteration 5: visual redesign and documentation
- Hero banner, company KPI cards with page tags and 🏆 leaders.
- Colour-blind-safe company colours (TCS blue, Infosys orange, HCLTech teal), checked with a colour-vision simulator.
- Thin-bar small-multiple charts with value labels; derived revenue-per-employee chart with its formula.
- Answer cards with citation chips (one chip per page), refusal cards with the reason.
- Light theme in `.streamlit/config.toml`.
- Full documentation in `docs/`: project documentation, user guide, developer guide, troubleshooting and FAQ. Added CONTRIBUTING and this changelog.

## Iteration 4: review fixes
- Every factual sentence must carry its own citation; uncited sentences are removed.
- Questions that mix a covered company with an uncovered one ("Wipro and TCS") are refused.
- The `RAG_LLM` environment variable sets the sidebar default; `ant auth login` profiles are detected.
- A fresh clone works without the PDFs; `ingest.py` explains what to do.
- 14 integration tests, including a fake LLM.

## Iteration 3: robustness
- Number grounding: every number in an answer must appear on the page it cites.
- Query expansion with a domain thesaurus and consistent stemming.
- Scope rules for share prices, forecasts, advice and out-of-range years.
- Printed page numbers shown when detected reliably.
- 72-question evaluation with dev, test and holdout splits; 15 unit tests.

## Iteration 2: bonus features
- Local LLM backend through Ollama (default `qwen2.5:7b-instruct`, uses any installed size of the same family).
- Multi-metric dashboard and "Compare all three" tab.
- Friendly message when the index hasn't been built.

## Iteration 1: core RAG
- Page-by-page extraction with rupee-sign fixes; 220-word page-bounded chunks.
- Hybrid BM25 + embedding retrieval with Reciprocal Rank Fusion.
- Grounded answers with citations and "Not found in the reports." refusals.
- Hand-verified comparison chart with `scripts/verify_metrics.py`.
- First evaluation harness.
