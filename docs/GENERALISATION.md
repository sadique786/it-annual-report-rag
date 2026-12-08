# Generalised Annual Report Analyst

**Author: Sadique** · branch `generalized`

The original project compares three fixed reports: TCS, Infosys and HCLTech, FY2025-26. This branch turns it into a tool that can compare the annual reports of **any set of companies, in any sector, over several years**. It keeps the same rule throughout: every number is traced to a page, and the app refuses instead of guessing.

This document covers what changed, how each part works, how to use it and how well it does. Each section starts with a short "idea" paragraph that explains the concept before the details.

---

## Contents

1. [What changed, at a glance](#1-what-changed-at-a-glance)
2. [Quick start](#2-quick-start)
3. [Corpus files: which reports to analyse](#3-corpus-files-which-reports-to-analyse)
4. [Sector packs: what to measure in each industry](#4-sector-packs-what-to-measure-in-each-industry)
5. [Automatic metric extraction, with proof](#5-automatic-metric-extraction-with-proof)
6. [Normalising before comparing](#6-normalising-before-comparing)
7. [Robust ingestion](#7-robust-ingestion)
8. [Scaling the search](#8-scaling-the-search)
9. [The generalised app](#9-the-generalised-app)
10. [Evaluation](#10-evaluation)
11. [Limitations and honest caveats](#11-limitations-and-honest-caveats)
12. [File map](#12-file-map)

---

## 1. What changed, at a glance

| # | Area | Before | Now |
|---|---|---|---|
| 1 | Which reports | Hard-coded in `src/config.py` | A YAML **corpus file** per comparison (`corpus/*.yaml`), chosen with `RAG_CORPUS` or the sidebar |
| 2 | Chart values | 15 rows typed in by hand | **Extracted automatically** from the text (rules, plus an LLM if one is available), each value kept only if its quote is on the cited page. Optional XBRL cross-check. Hand-verified rows still win. |
| 3 | What to measure | Five IT metrics | **Sector packs** (`packs/*.yaml`): IT, banking, pharma, manufacturing, plus common metrics. Each pack holds its own metrics, synonyms and peer names. |
| 4 | Comparing | Same unit assumed | **Normalisation**: crore, lakh, million and billion scales, currency conversion at a stated rate, and flags for different fiscal-year ends, consolidated against standalone, and definitions that vary |
| 5 | Reading PDFs | Rupee-glyph fixes for three known fonts | **Generic** currency-glyph detection, header and footer removal, tables rebuilt as sentences, OCR for scanned pages |
| 6 | Search | rank-bm25 and a NumPy matrix | **Sparse BM25** (scipy), a **FAISS** vector index with company, year and sector filters, and a **reranker** |
| 7 | App | Three fixed companies | Corpus switcher, sector and **peer-group** filters, highlight one company, **multi-year trends**, small multiples for more than eight companies, a metrics review tab and an **upload tab** |
| 8 | Evaluation | One 72-question set | Plus **per-sector question sets**, questions **generated from verified metrics**, and an **extraction scorer** |

The default corpus (TCS, Infosys and HCLTech) still behaves as before. Its evaluation scores are in [section 10](#10-evaluation).

![Synthetic multi-sector corpus on the dashboard](screenshots/gen_dash_synthetic.png)

---

## 2. Quick start

```bash
git fetch origin && git checkout generalized
pip install -r requirements.txt          # adds pyyaml, scipy, faiss-cpu, pytesseract, reportlab
brew install tesseract                   # optional, only for scanned pages (Linux: apt install tesseract-ocr)

# The default corpus (TCS, Infosys, HCLTech)
python src/build_index.py
python src/extract_metrics.py            # writes data/metrics_auto.csv and data/metrics_review.csv
streamlit run app.py

# The synthetic multi-sector corpus (three fictional companies: textiles, a bank, a pharma company;
# the PDFs are in tests/fixtures/synthetic/, rebuilt by make_report.py and make_sector_reports.py)
export RAG_CORPUS=synthetic
python src/ingest.py && python src/build_index.py && python src/extract_metrics.py
streamlit run app.py                      # or keep the default and switch corpus in the sidebar
```

To analyse **your own reports**, use the app's ➕ **Add a report** tab, or write a corpus file ([section 3](#3-corpus-files-which-reports-to-analyse)) and run the same three commands with `RAG_CORPUS=<name>`.

---

## 3. Corpus files: which reports to analyse

**Idea.** A *corpus* is the set of documents a RAG system searches. Before this change the corpus was baked into the code. Now a small YAML file describes it, so adding a company is an edit to data, not to code.

`corpus/default.yaml` (shortened):

```yaml
name: Indian IT services, FY2025-26
data_dir: data                 # where pages, chunks, index and metrics are written
reports_dir: reports           # where the PDFs are
target_currency: INR           # money is compared in this currency
fx: {}                         # exchange rates, only needed if reports use different currencies
reports:
  - company: TCS               # short name used everywhere in the app
    legal_name: Tata Consultancy Services Limited
    aliases: [tata consultancy services, tata consultancy]
    sector: it                 # which sector pack to use (packs/it.yaml)
    fiscal_year: FY2025-26     # label shown to people
    period_end: 2026-03-31     # the date the fiscal year ends; drives year checks and alignment
    basis: consolidated        # or standalone
    currency: INR
    file: TCS_FY25.pdf
    title: Integrated Annual Report 2025-26
```

`corpus/synthetic.yaml` mixes three sectors, a December year-end and a USD reporter, and gives an exchange rate:

```yaml
fx:
  USD_INR: {rate: 85.0, date: 2025-12-31, source: "illustrative rate for this synthetic test only"}
```

**How it is used.** `src/config.py` reads the file named by `RAG_CORPUS`. It accepts a name (`synthetic`), a path, or nothing, which means `default`. The app's sidebar lists every file in `corpus/`, so keep corpora you want to switch between there; a path works for the command-line scripts. It then exposes `COMPANIES`, `ALIASES`, `SECTORS`, `REPORTS`, `REPORT_YEARS` and the data paths to every other module. Each corpus has its own `data_dir`, so indexes never mix.

Things that used to be hard-coded now come from the corpus:

- **Company names in questions**: from `company` and `aliases`.
- **The year range a question may ask about**: from `period_end`. A question about a year more than five years before the earliest report, or after the latest, is refused.
- **"Not covered" companies**: the peer names in the sector packs. Also any capitalised name in the question that appears nowhere in the reports.
- **The refusal message**: lists the companies of the current corpus.

---

## 4. Sector packs: what to measure in each industry

**Idea.** Each industry reports different KPIs. Banks have NPAs and CASA, pharma companies have R&D spend, manufacturers have EBITDA margin and capacity use. A *pack* is a YAML file that teaches the system one sector's vocabulary, so the code stays sector-neutral.

`packs/common.yaml` applies to every company: revenue, revenue growth, profit after tax, employees, dividend per share and EPS. Each sector pack adds its own metrics:

| Pack | Metrics |
|---|---|
| `it.yaml` | operating margin, voluntary attrition, deal wins (TCV) |
| `banking.yaml` | NIM, gross NPA, net NPA, CASA ratio, capital adequacy (CRAR) |
| `pharma.yaml` | R&D spend, R&D as % of revenue, ANDA filings, EBITDA margin |
| `manufacturing.yaml` | EBITDA margin, capacity utilisation, capex, export share |

A metric entry looks like this:

```yaml
  - id: gnpa
    name: Gross NPA ratio
    kind: percent                  # percent | money | count | ratio | per_share
    query: gross non performing assets ratio gnpa       # used to retrieve candidate pages
    match: '\bgross (?:npa|non[- ]performing)\b|\bgnpa\b'   # a sentence must match this
    exclude: '\bnet npa\b|\bnnpa\b'                     # and must not match this
    lower_is_better: true          # the dashboard's 🏆 goes to the lowest value
    definition_varies: false       # true adds a "definitions differ" warning on comparison
    min: 0                         # optional sanity bounds (min and/or max)
    # money metrics may also list XBRL tags for the cross-check, e.g.
    # xbrl: [RevenueFromOperations]
```

Packs also carry:

- **`synonyms`**, which replace the old hard-coded thesaurus. For example, "bad loans" expands to "gnpa nnpa non performing assets", so a plain-English question finds the technical sentence.
- **`peers`**, well-known companies in the sector. A question about a peer that is not in the corpus is refused rather than answered from the wrong report.

**To add a sector**, copy a pack, rename it, change `sector:` and `label:`, and list the metrics. Then set `sector: <name>` on the reports in your corpus file. No code changes are needed.

---

## 5. Automatic metric extraction, with proof

**Idea.** Hand-typing chart values does not scale to many companies. Values that a program extracts, though, can be wrong. The answer is to extract automatically and then **prove** each value. A value is kept only if the exact sentence it came from is on the cited page and contains that number. Anything that fails goes to a review list instead of the chart.

```
python src/extract_metrics.py                 # all companies, auto backend
python src/extract_metrics.py --company Zenara -v
python src/extract_metrics.py --backend extractive   # rules only, no LLM
```

### 5.1 Pipeline

```
for each company and each metric in its packs:
  1. retrieve candidate pages        (the metric's query, filtered to that company)
  2. rule extractor                  sentences matching `match`, not `exclude`; picks the number
                                     next to the match and reads its unit (%, ₹ crore, US$ million...)
                                     and period (FY 2026, 2025, "previous year"...)
  3. LLM extractor (if available)    asks for JSON {value, unit, period, page, quote}
  4. verify each candidate           quote is on the page (after undoing table rebuilds);
                                     value appears in the quote; sanity checks (percent within
                                     -100..100, no negative money or counts, the pack's `min`/`max`,
                                     e.g. headcount >= 100)
  5. score                           verified first; a bonus when rules and LLM agree and when
                                     the sentence names the metric closely
  6. XBRL cross-check (optional)     if an XBRL file exists, compare with the tagged fact
  7. write                           data/metrics_auto.csv (best per company, metric and period)
                                     data/metrics_review.csv (failures, with the reason)
```

**Curated rows win.** If `metrics.csv` already has a hand-verified value for the same company, metric and period, the automatic row is marked `superseded by curated`.

### 5.2 Statuses

| Status | Meaning | Shown in charts? |
|---|---|---|
| `curated` | Hand-verified row in `metrics.csv` | Yes |
| `verified+xbrl` | Quote on page, value in quote, and matches the XBRL fact | Yes |
| `verified` | Quote on page, value in quote | Yes |
| `superseded by curated` | A curated row covers it | No |
| *(review list)* | Failed a check: quote not on page, value not in quote, out of range, or XBRL mismatch | No; shown in 🧾 Metrics & review |

### 5.3 XBRL

Indian listed companies file financial statements in XBRL with the exchanges. If you save that file as `<data_dir>/xbrl/<Company>.xml`, `src/xbrl.py` reads its facts for the matching period. The check applies to money metrics whose pack entry lists `xbrl` tags. It skips segment and scenario contexts, so a segment's revenue is never taken for the group's. A mismatch moves the value to the review list. A match marks it `verified+xbrl`. The synthetic corpus includes `tests/fixtures/synthetic/xbrl/Vellora.xml` to exercise this.

---

## 6. Normalising before comparing

**Idea.** Two numbers can both be right and still not be comparable. Typical cases: ₹ crore against US$ million, a March year-end against a December one, a bank's standalone figures against a group's consolidated ones, or two definitions of "margin". Normalising converts what can be converted and **says out loud** what cannot.

`src/normalize.py`, `comparable(rows, packs, fx)`:

| Check | What happens |
|---|---|
| Scale | crore, lakh, million, billion and thousand are converted to the target scale: crore when the corpus's `target_currency` is INR, million otherwise |
| Currency | Converted at the rate in the corpus file's `fx`, with the rate, its date and its source shown. With no rate, the value is shown unconverted and flagged. |
| Per-share values | Kept in their own currency (USD per share stays USD) and converted at the same stated rate |
| Fiscal-year end | Different `period_end` months produce a warning; values are aligned on the year the period ends |
| Basis | A mix of consolidated and standalone produces a warning |
| Definitions | A metric with `definition_varies: true` in its pack produces a warning with the explanation |

Every warning appears in the "Before you compare" card beside the chart. Every conversion appears in the traceability table's **conversion** column.

![Compare tab: converted value, warnings and traceability](screenshots/gen_compare_synthetic.png)

> **FX caveat.** The synthetic corpus uses an *illustrative* 85 ₹/US$. For real comparisons, put the rate you want in `fx`, with its date and source, for example the RBI reference rate on the period-end date.

---

## 7. Robust ingestion

**Idea.** PDFs from different companies break text extraction in different ways. The fixes are written so they detect each problem rather than know each company.

| Problem | Fix in `src/ingest.py` |
|---|---|
| The ₹ sign comes out as a random letter (TCS prints it as H, J or B; Infosys as `) | `detect_currency_glyphs` finds a single character that keeps appearing right before an Indian-grouped number (`H 2,55,324`) and treats it as ₹ for that report only |
| Running headers and footers glued into sentences | `strip_running_lines` removes lines that repeat on more than 30% of pages |
| Tables become lines of loose numbers | `rebuild_tables` turns a row with a label and numbers into a sentence: `Revenue (FY 2026: 4,812.6; FY 2025: 4,391.2).` It uses the column headers when it can find them. `untable()` reverses this so quotes can still be found on the original page. |
| Scanned pages have no text | Pages with fewer than 30 characters that contain images are run through Tesseract OCR (`pytesseract`). The page is marked `ocr: true`. |

Page rows and chunks now also carry `sector`, `period_end` and `basis`, so search can filter on them.

---

## 8. Scaling the search

**Idea.** Three reports produce about 3,600 chunks; fifty reports would produce about 60,000. Brute-force NumPy search and pure-Python BM25 get slow at that size. Larger corpora also need better ranking, because more pages look alike.

| Part | File | What it does |
|---|---|---|
| Sparse BM25 | `src/search_index.py` (`SparseBM25`) | The same scores as rank-bm25, computed as one sparse matrix product (scipy CSR). Much faster on big corpora. |
| Vector index | `src/search_index.py` (`VectorStore`) | FAISS `IndexFlatIP` (exact cosine) with `IDSelectorBatch`, so a search can be limited to some companies, years or sectors *inside* the index rather than filtered afterwards |
| Filters | `src/retrieve.py` | `Retriever.search(question, companies=..., years=..., sectors=...)` |
| Reranker | `src/rerank.py` | Rescores the top 30 with a cross-encoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`) if it can be loaded. Otherwise a lexical proximity reranker rewards chunks where the question's terms appear close together. Fused as a third ranker in RRF. `RAG_RERANK=auto, cross, lexical or off`. |

**Why FAISS and not pgvector?** FAISS is a library: `pip install` and it runs, with nothing else to operate. pgvector is the next step if several people share one corpus server. The `VectorStore` class is the single place to change.

---

## 9. The generalised app

| Area | What's new |
|---|---|
| Sidebar · **Reports to analyse** | Switch corpus without restarting. Every module reloads its configuration. |
| Sidebar · **Sectors** and **Peer group** | Restrict every tab to some companies |
| Sidebar · **Highlight one company** | Others turn grey, so one company stands out against its peers |
| 📈 Dashboard | One card per company with its own sector's KPIs; shared metrics side by side. Above eight companies, small multiples. |
| 📊 Compare a metric | Normalised values, the "Before you compare" card, and a traceability table with the original value, the compared value and the conversion |
| 📉 **Trends** | Every period a report discloses (current and prior-year columns, multi-year tables) on a true year axis, one line per company |
| 🆚 Compare companies | The same question asked of each company in the peer group |
| 🧾 **Metrics & review** | Every value used, with status, method and quote, and the review list of rejected candidates |
| ➕ **Add a report** | Upload a PDF, name the company, pick its sector, year-end, basis and currency. The app writes `corpus/my_reports.yaml` and runs ingest, indexing and extraction. |

Colours follow a fixed order of eight colour-blind-checked hues. The first three stay TCS blue, Infosys orange and HCLTech teal. A company keeps its colour when you filter the peer group. Past eight companies, colour no longer identifies a company: small multiples and labels do.

![Trends](screenshots/gen_trends_it.png)

![Metrics & review](screenshots/gen_review_synthetic.png)

![Add a report](screenshots/gen_add_report.png)

---

## 10. Evaluation

**Idea.** "It generalises" is a claim, so it needs a measurement on data the system was not tuned on.

### 10.1 The original three-company questions (extractive mode, no LLM)

| Split | Retrieval | Citation | Correct | False refusals | Correct refusals |
|---|---|---|---|---|---|
| dev, before | 16/16 | 13/16 | 10/16 | 0/16 | 6/6 |
| dev, after | 16/16 | 12/16 | 10/16 | 0/16 | 6/6 |
| test, before | 17/20 | 10/20 | 9/20 | 0/20 | 11/12 |
| test, after | 17/20 | 11/20 | 10/20 | 0/20 | 11/12 |
| holdout, before | 11/12 | 6/12 | 7/12 | 1/12 | 6/6 |
| holdout, after | 11/12 | 6/12 | 7/12 | 2/12 | 6/6 |

The generalisation did not cost accuracy on the original task. The holdout set was not used for tuning; its one extra false refusal is reported as it came.

### 10.2 New sectors (synthetic corpus, hand-written questions)

```
RAG_CORPUS=synthetic python eval/run_eval.py extractive --questions eval/sectors/banking.json
```

| Sector set | Retrieval | Citation | Correct | False refusals | Correct refusals |
|---|---|---|---|---|---|
| manufacturing | 16/16 | 15/16 | 14/16 | 0/16 | 5/5 |
| banking | 10/10 | 9/10 | 9/10 | 1/10 | 4/4 |
| pharma | 9/9 | 7/9 | 7/9 | 1/9 | 4/4 |

### 10.3 Questions generated from verified metrics

`eval/generate_questions.py` writes a question for each verified value ("What was Zenara's R&D spend in 2025?"), with the expected number in every format a report might print it and the gold page. It also adds unanswerable questions: a year that is not covered, or a company that is not in the corpus.

| Corpus | Correct |
|---|---|
| synthetic | 33/41 |
| IT (default) | 23/54 |

The IT score is lower because many generated questions ask about prior-year values that appear only in dense financial tables, which extractive mode handles worst. Generated questions are only as good as the extracted values behind them, so treat these as a regression signal, not a headline number.

### 10.4 Extraction accuracy

```
python src/extract_metrics.py && python eval/eval_extraction.py
```

| Corpus | Correct | Wrong | Missing |
|---|---|---|---|
| synthetic (30 known values) | 30 | 0 | 0 (3 also XBRL-confirmed) |
| real IT reports (15 hand-verified values) | 9 | 4 | 2 |

None of the four wrong values on the real reports reaches a chart, because the curated rows supersede them. They show why automatic values on a new corpus should be reviewed in 🧾 Metrics & review before anyone relies on them.

### 10.5 Tests

`pytest -q` runs 45 tests, including 15 in `tests/test_generalised.py`. They cover:

- corpus loading
- packs
- `year_of`
- currency-glyph detection
- table rebuild and `untable`
- OCR on the scanned synthetic page
- sparse BM25 equality with rank-bm25
- FAISS filters
- extraction against the synthetic truth
- XBRL cross-check
- normalisation and FX
- scope rules generated from the corpus

---

## 11. Limitations and honest caveats

- **The LLM extractor and the cross-encoder reranker are untested here.** The build sandbox could not reach model downloads or an API key. Both are covered by mock tests, and both fall back automatically, to rules and to the lexical reranker. Run `extract_metrics.py` with Claude or Ollama on your machine and compare `eval_extraction.py` before and after.
- **Rule extraction on real reports is 9/15.** Good enough to propose values with proof, not to publish them unreviewed.
- **FX rates are whatever the corpus file says.** The synthetic rate is illustrative.
- **Tables are rebuilt from text lines,** not read with a layout-aware parser such as pdfplumber or Camelot. Complex multi-level headers can still be misread; verification catches most of the resulting errors.
- **pgvector is not implemented.** FAISS is, behind a small interface.
- **OCR needs the Tesseract program** installed on the machine, not just the Python package.
- **Multi-year trends come only from what the reports print** (current and prior-year columns, five- or ten-year summaries). For a longer history, add older reports for the same company to the corpus.

---

## 12. File map

| Path | Role |
|---|---|
| `corpus/default.yaml`, `corpus/synthetic.yaml` | Corpus definitions |
| `packs/*.yaml` | Sector packs |
| `src/config.py` | Loads the corpus and packs; all paths |
| `src/ingest.py` | Glyphs, headers, tables, OCR; writes pages and chunks |
| `src/search_index.py` | `SparseBM25`, `VectorStore` (FAISS) |
| `src/rerank.py` | Cross-encoder or lexical reranker |
| `src/retrieve.py` | Hybrid search with filters and RRF |
| `src/extract_metrics.py` | Rule and LLM extraction, verification, review list |
| `src/xbrl.py` | XBRL facts for the cross-check |
| `src/normalize.py` | Units, FX, alignment flags |
| `scripts/try_report.py` | One-off run on any PDF in a scratch corpus |
| `eval/sectors/*.json` | Per-sector question sets |
| `eval/generate_questions.py` | Questions from verified metrics |
| `eval/eval_extraction.py` | Extraction scorer |
| `tests/fixtures/synthetic/` | Fictional reports (textiles, bank, pharma), answer keys, metric truth, XBRL |
| `tests/test_generalised.py` | Tests for everything above |
