<div align="center">

# IT Annual Report Analyst

### Comparing the FY2025-26 annual reports of TCS, Infosys and HCLTech with grounded, cited AI answers

**Project documentation**

| | |
|---|---|
| **Author** | Sadique ([@sadique786](https://github.com/sadique786)) |
| **Event** | HCLTech AI Hackathon, NIT Kurukshetra |
| **Use case** | Use Case 2: IT Companies in India |
| **Repository** | https://github.com/sadique786/it-annual-report-rag |
| **Document version** | 1.0 |
| **Software version** | Iteration 5 (visual redesign) |
| **Date** | December 2026 |
| **Status** | Working increment, all requirements met |

</div>

---

## Document control

| Version | Date | Author | Change |
|---|---|---|---|
| 1.0 | Dec 2026 | Sadique | First complete project documentation, covering iterations 1 to 5 |

**Who should read what**

| Reader | Start with |
|---|---|
| A judge or reviewer with 5 minutes | [1. Project overview](#1-project-overview), [9. Evaluation criteria](#9-evaluation-criteria) |
| Someone who wants to run the app | [User guide](USER_GUIDE.md) |
| A developer who wants to change the code | [8. High-level architecture](#8-high-level-architecture), then the [Developer guide](DEVELOPER_GUIDE.md) |
| A student learning how RAG works | [8. High-level architecture](#8-high-level-architecture) and [10. Learning resources](#10-learning-resources) |
| Something is broken | [Troubleshooting and FAQ](TROUBLESHOOTING.md) |

## Contents

1. [Project overview](#1-project-overview)
2. [Problem statement](#2-problem-statement)
3. [Project objectives](#3-project-objectives)
4. [Scope](#4-scope)
5. [Expected deliverables](#5-expected-deliverables)
6. [Functional requirements](#6-functional-requirements)
7. [Technical requirements](#7-technical-requirements)
8. [High-level architecture](#8-high-level-architecture)
9. [Evaluation criteria](#9-evaluation-criteria)
10. [Learning resources](#10-learning-resources)
11. [Implementation roadmap](#11-implementation-roadmap)
12. [Risks, limitations and mitigations](#12-risks-limitations-and-mitigations)
- [Appendix A. Student and contributor guidelines](#appendix-a-student-and-contributor-guidelines)
- [Appendix B. Glossary](#appendix-b-glossary)
- [Appendix C. Data dictionary](#appendix-c-data-dictionary)
- [Appendix D. Configuration reference](#appendix-d-configuration-reference)
- [Appendix E. Requirements traceability matrix](#appendix-e-requirements-traceability-matrix)

---

## 1. Project overview

Annual reports are the most reliable public source about a listed company, but they are long. The three reports in this project run to **1,230 pages** in total (TCS 361, Infosys 384, HCLTech 485). Finding one number, and checking that it means the same thing in all three reports, takes an analyst hours.

**IT Annual Report Analyst** is a web app that does this in seconds and shows its evidence. It has two parts:

- **A comparison dashboard.** Five headline metrics (revenue, revenue growth, operating margin, employees and voluntary attrition) are shown side by side. Every value carries the PDF page it came from, and a script proves each value is printed on that page.
- **A question box.** You ask a question in plain English, such as "What was Infosys's attrition rate?". The answer cites the company, report and page for every sentence. If the reports don't contain the answer, the app says **"Not found in the reports."** instead of guessing.

The technique behind the question box is **retrieval-augmented generation (RAG)**. The app first *retrieves* the few passages that are most likely to contain the answer, and only then asks a language model to *generate* an answer from those passages alone. Several automatic checks then make sure each sentence is supported by the page it cites.

The app works in three modes, so it runs anywhere:

| Mode | Needs | Best for |
|---|---|---|
| Claude (cloud) | An Anthropic account (`ant auth login`) or API key | Best answer quality |
| Local LLM (Ollama) | Ollama and a `qwen2.5` model on your computer | Fully offline, private, free |
| Extractive (no LLM) | Nothing | Quoting the best sentences verbatim with pages |

![Dashboard](screenshots/redesign_dash.png)

## 2. Problem statement

> Compare and analyse the FY annual reports of three Indian IT services companies (TCS, Infosys and HCLTech).
>
> **R1.** Produce at least one comparison chart. Every value must carry its report page, and the chart must state whether units and fiscal years match.
>
> **R2.** Provide a question box that answers only from the reports, with citations (company, report, page), and says "not found" for questions the reports cannot answer. Demonstrate 3 answerable and 2 unanswerable questions.

*(Paraphrased from the hackathon brief.)*

**Why this is hard**

1. **The documents are large and messy.** Reports have multi-column layouts, two-page spreads, tables flattened into text, and fonts that turn the rupee sign into other characters (`` ` `` in Infosys, `H` in TCS).
2. **The same idea is written in different ways.** A user asks about "staff turnover", the report says "voluntary attrition". A user asks "how much money did HCLTech make", the report says "revenue from operations".
3. **Language models make things up.** Left alone, a model will answer from memory or mistype a number. In finance, a confident wrong number is worse than no answer.
4. **Numbers are not always comparable.** "Operating margin" is defined differently by each company. A fair comparison has to say so.
5. **Page numbers are ambiguous.** The page printed at the bottom of a report page rarely matches the PDF page number your viewer shows.

## 3. Project objectives

| # | Objective | How we measure it |
|---|---|---|
| O1 | Every number shown in the chart can be traced to an exact page and quote | `scripts/verify_metrics.py` finds 15 of 15 quotes on their pages |
| O2 | Every answer sentence cites a real page that supports it | Per-sentence citation and number checks; citation-hit rate in the evaluation |
| O3 | The system refuses honestly instead of guessing | Correct-refusal rate on unanswerable questions (6 of 6 on the holdout set) |
| O4 | It runs on a laptop, with or without internet or an API key | Three answer modes; LSA fallback when the embedding model can't be downloaded |
| O5 | Results are measured honestly, not tuned to look good | 72-question evaluation with a holdout split frozen before tuning |
| O6 | Anyone can run, understand and extend it | This documentation, 29 automated tests, a clean-clone setup |

## 4. Scope

**In scope**

- The three FY2025-26 integrated annual reports of TCS, Infosys and HCLTech.
- Consolidated figures, as reported under Ind AS.
- Questions about facts stated in those reports.

**Out of scope (the app refuses these on purpose)**

- Other companies, such as Wipro or Accenture, even when mixed with an in-scope company.
- Share prices, price targets, forecasts and investment advice.
- Years the reports don't cover (before 2021 or after 2027).
- Facts from news, websites or the model's own memory.

**Assumption about the file names.** The PDFs are named `*_AR_FY25.pdf`, but the cover of each one says 2025-26 (the year ended 31 March 2026). The app labels each report by what the report says about itself.

## 5. Expected deliverables

| # | Deliverable | Where | Status |
|---|---|---|---|
| D1 | Working web app (dashboard, comparison chart, question box) | `app.py` | Done |
| D2 | Comparison chart with page references and unit/FY notes (R1) | "📊 Compare a metric" tab, `data/metrics.csv` | Done |
| D3 | Grounded Q&A with citations and refusals (R2) | "💬 Ask the reports" tab, `src/answer.py` | Done |
| D4 | Proof that chart values are on their pages | `scripts/verify_metrics.py` | Done, 15/15 |
| D5 | Evaluation harness and question set | `eval/run_eval.py`, `eval/questions.json` | Done, 72 questions |
| D6 | Automated tests | `tests/` | Done, 29 pass |
| D7 | README with run steps, failed attempts, team contributions and source register | `README.md` | Done; team sentences and download dates to be filled in by the team |
| D8 | REPORT.md (about 300 words, 8 required items) | `REPORT.md` | Done |
| D9 | Bonus: multi-metric dashboard, "compare all three", local LLM | App tabs, `src/llm.py` | Done |
| D10 | Project documentation | `docs/` | Done (this document) |

**Demo script (3 answerable, 2 unanswerable).** These were checked in extractive mode, which needs no LLM, so they work on any machine.

| # | Question | Expected behaviour |
|---|---|---|
| 1 | What was TCS's voluntary attrition in FY 2026? | Answers 13.7%, cites TCS p.56 |
| 2 | What was Infosys's consolidated revenue in fiscal 2026? | Answers ₹1,78,650 crore, cites Infosys p.78 |
| 3 | What dividend did Infosys recommend? | Answers a final dividend of ₹25 per share, cites Infosys p.244 |
| 4 | How many employees does Wipro have? | "Not found in the reports." (company out of scope) |
| 5 | What will TCS's share price be next year? | "Not found in the reports." (forecast and share price) |

## 6. Functional requirements

Priorities use MoSCoW: **M**ust, **S**hould, **C**ould.

### 6.1 Data preparation

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Extract the text of each PDF one page at a time, keeping company, report title, fiscal year and PDF page number with every page. | M |
| FR-2 | Repair known extraction errors, such as garbled rupee signs, so numbers can be matched. | M |
| FR-3 | Split pages into overlapping chunks that never cross a page boundary, so every chunk cites exactly one page. | M |
| FR-4 | Detect the printed page number where it can be done reliably, and leave it blank where it can't. | S |
| FR-5 | Work on a fresh clone without the PDFs, using the committed extracted text. | S |

### 6.2 Comparison chart (R1)

| ID | Requirement | Priority |
|---|---|---|
| FR-6 | Show at least one chart comparing the three companies on the same metric. | M |
| FR-7 | Show the source page for every value, on the chart and in a traceability table with the exact quote. | M |
| FR-8 | State the unit and fiscal year, and say where definitions differ between companies. | M |
| FR-9 | Provide a script that fails if any chart quote is not on its stated page or does not contain its value. | M |
| FR-10 | Show all metrics together in a dashboard, and mark derived figures as our own calculation. | C |

### 6.3 Question answering (R2)

| ID | Requirement | Priority |
|---|---|---|
| FR-11 | Accept a free-text question and return an answer built only from the reports. | M |
| FR-12 | Cite company, report and page for every factual sentence. | M |
| FR-13 | Reply "Not found in the reports." when the reports don't answer the question. | M |
| FR-14 | Refuse questions about other companies, share prices, forecasts, advice and out-of-range years. | M |
| FR-15 | Remove any sentence whose numbers do not appear on the page it cites, and show the user what was removed. | S |
| FR-16 | Answer the same question separately for each company ("compare all three"). | C |
| FR-17 | Let the user choose Claude, a local LLM or no LLM, and fall back automatically when one is unavailable. | S |
| FR-18 | Show the retrieved evidence and the quoted passage behind each citation. | S |

### 6.4 Non-functional requirements

| ID | Requirement | How it is met |
|---|---|---|
| NFR-1 Accuracy | No made-up numbers or pages | Five refusal and verification layers (section 8.4) |
| NFR-2 Transparency | The user can check every claim | Page tags, citation chips, quoted evidence, traceability table |
| NFR-3 Portability | Runs offline on a laptop | Ollama or extractive mode; LSA fallback for embeddings |
| NFR-4 Performance | Interactive answers | Indexes are loaded once and cached; a retrieval takes well under a second on a laptop. LLM time depends on the model. |
| NFR-5 Reproducibility | Same input gives the same output | Temperature 0 for Ollama; pinned dependency versions |
| NFR-6 Accessibility | Readable for colour-blind users | Company colours checked with a colour-vision simulator; values always printed as text |
| NFR-7 Security | No secrets in the repository | Keys come from environment variables or `ant auth login`; `.env` and `secrets.toml` are git-ignored |
| NFR-8 Maintainability | Easy to change safely | Small single-purpose modules, 29 tests, an evaluation harness |

## 7. Technical requirements

### 7.1 Hardware

| | Minimum | Recommended |
|---|---|---|
| CPU | Any 64-bit CPU | Apple silicon or a recent x86 CPU |
| RAM | 4 GB (extractive or Claude mode) | 16 GB to run a 7B local model; 8 GB is enough for `qwen2.5:3b-instruct` |
| Disk | 1 GB for code, data and indexes | About 6 GB more for a local model |
| Network | Only for `pip install` and, optionally, Claude | None after setup in Ollama or extractive mode |

### 7.2 Software

| Component | Version | Why |
|---|---|---|
| Python | 3.10 or newer (tested on 3.13) | Language |
| pypdfium2 | ~5.15 | Fast, accurate page-by-page PDF text extraction |
| rank-bm25 | 0.2.2 | BM25 keyword search |
| scikit-learn | ~1.9 | LSA fallback (TF-IDF plus truncated SVD) |
| numpy, pandas | ~2.5, ~3.1 | Vectors and tables |
| sentence-transformers | ~6.3 (optional) | `BAAI/bge-small-en-v1.5` embeddings |
| streamlit | ~1.68 | Web user interface |
| plotly | ~7.2 | Interactive charts |
| anthropic | ~2.18 | Claude API client |
| pytest | ~9.0 | Tests |
| Ollama | Any recent version (optional) | Runs a local LLM; default model `qwen2.5:7b-instruct` |

The exact pins are in [`requirements.txt`](../requirements.txt).

### 7.3 Inputs

| Company | File (in `reports/`) | Title | Fiscal year | Pages |
|---|---|---|---|---|
| TCS | `TCS_AR_FY25.pdf` | TCS Integrated Annual Report 2025-26 | FY2025-26 | 361 |
| Infosys | `Infosys_AR_FY25.pdf` | Infosys Integrated Annual Report 2025-26 | FY2025-26 | 384 |
| HCLTech | `HCLTech_AR_FY25.pdf` | HCLTech Annual Report 2025-26 | FY2025-26 | 485 |

The PDFs are not stored in git (about 41 MB). The extracted text (`data/pages.jsonl`, `data/chunks.jsonl`) is committed, so the app runs without them. Download links are in the README's source register.

## 8. High-level architecture

### 8.1 System context

```mermaid
flowchart LR
    U([User in a browser]) -->|question, metric choice| APP[Streamlit app<br/>app.py]
    APP -->|answer with citations| U
    APP --> RAG[RAG engine<br/>src/]
    RAG --> IDX[(Indexes and chunks<br/>data/)]
    RAG -. optional .-> CL[Claude API<br/>cloud]
    RAG -. optional .-> OL[Ollama<br/>local LLM]
    PDF[(Annual report PDFs<br/>reports/)] -->|offline, once| PREP[Ingest and index<br/>scripts]
    PREP --> IDX
```

### 8.2 Offline pipeline (run once)

```mermaid
flowchart LR
    A[3 PDFs<br/>1,230 pages] -->|ingest.py<br/>extract per page, fix ₹| B[pages.jsonl<br/>1,230 rows]
    B -->|ingest.py<br/>220-word chunks, 50 overlap| C[chunks.jsonl<br/>3,594 chunks]
    C -->|build_index.py| D[BM25 index<br/>bm25.pkl]
    C -->|build_index.py| E[Dense vectors<br/>bge-small or LSA]
    M[metrics.csv<br/>15 hand-picked values] -->|verify_metrics.py| V{Quote on<br/>its page?}
    B --> V
```

### 8.3 Online question answering (each question)

```mermaid
flowchart TD
    Q[Question] --> G0{Gate 0<br/>scope rules}
    G0 -->|other company, share price,<br/>forecast, bad year| NF[Not found in the reports]
    G0 --> X[Query expansion<br/>stemming + thesaurus]
    X --> R[Company-aware hybrid retrieval<br/>BM25 + vectors, fused with RRF]
    R --> G1{Gate 1<br/>key terms together<br/>in one passage?}
    G1 -->|no| NF
    G1 --> LLM[LLM answers only from<br/>numbered sources S1..Sn]
    LLM --> G2{Gate 2<br/>NOT_FOUND?}
    G2 -->|yes| NF
    G2 --> CA{Check A<br/>citations are real sources?}
    CA -->|none valid| NF
    CA --> CB{Check B<br/>each sentence cited, and its<br/>numbers on the cited page?}
    CB -->|failing sentences removed| ANS[Answer + citation chips<br/>company, report, page]
    CB -->|nothing survives| NF
```

Without an LLM, the "LLM" box is replaced by an extractive step: the best-scoring sentences are quoted verbatim, with their own sentence-level gate.

### 8.4 Components

| Layer | Module | Responsibility | Key idea |
|---|---|---|---|
| Configuration | `src/config.py` | Report list, paths, chunk size, model names | One place to change settings |
| Extraction | `src/ingest.py` | PDF to page text, text clean-up, printed page labels, chunking | Page-bounded chunks make citations exact |
| Text processing | `src/textutil.py` | Tokenising, stop words, stemming, currency normalisation, thesaurus | Match how people ask to how reports write |
| Indexing | `src/build_index.py` | BM25 index and dense vectors (bge-small, or LSA offline) | Two complementary kinds of search |
| Retrieval | `src/retrieve.py` | Company detection, hybrid search, Reciprocal Rank Fusion, coverage score | Each company gets its own evidence |
| Answering | `src/answer.py` | Scope rules, refusal gates, prompt, citation and number checks, extractive mode | Refuse rather than guess |
| LLM backends | `src/llm.py` | Claude, Ollama, auto-selection and fall-back | Same prompt and checks for every model |
| User interface | `app.py` | Dashboard, charts, Q&A, compare-all-three, sources | Every number shows its page |
| Quality | `scripts/verify_metrics.py`, `eval/`, `tests/` | Chart proof, evaluation, unit and integration tests | Measured, not assumed |

### 8.5 Key design decisions

| Decision | Alternatives considered | Why we chose it |
|---|---|---|
| Chunks never cross a page | Fixed-size chunks across pages | A chunk spanning two pages cannot be cited to one page |
| 220 words with 50 overlap | 100 or 500 words | Large enough to hold a sentence with its context, small enough to rank precisely; the overlap keeps sentences that straddle a boundary |
| Hybrid BM25 plus vectors | Vectors only | Financial questions mix exact tokens (13.7%, ₹, CEO) with paraphrase ("staff turnover") |
| Reciprocal Rank Fusion | Weighted score sum | Uses ranks only, so BM25 and cosine scores never need calibrating |
| Company-aware retrieval | One global search | One long report would otherwise crowd out the others |
| Hand-verified chart values | LLM-extracted values | Chart values are 20% of the score; a verified quote is provable |
| Layered refusals | Trust the LLM's judgement | Small models rarely say "I don't know" on their own |
| No vector database or LangChain | FAISS, Chroma, LangChain | 3,594 chunks fit in memory; fewer moving parts are easier to explain and debug |

## 9. Evaluation criteria

### 9.1 Hackathon rubric and how this project addresses it

| Criterion | Points | What we did | Evidence |
|---|---|---|---|
| Working increment | 20 | App runs from a clean clone in three modes | README run steps, `tests/test_integration.py` |
| Chart traceability | 20 | Every value has a PDF page, an exact quote and unit/FY notes | `verify_metrics.py` 15/15, traceability table |
| Citation accuracy | 30 | Page-bounded chunks, per-sentence citations, number grounding | Citation-hit in `eval/run_eval.py` |
| Honest refusals | 10 | Scope rules, coverage gate, LLM NOT_FOUND, verification checks | Correct refusals 6/6 on holdout |
| REPORT.md | 20 | About 340 words covering all 8 items | `REPORT.md` |
| Bonus | 20 | Dashboard, compare-all-three, local LLM, evaluation, tests | App tabs, `src/llm.py`, `eval/`, `tests/` |

### 9.2 Our own evaluation

The evaluation set has **72 questions** in three splits:

| Split | Answerable | Unanswerable | Purpose |
|---|---|---|---|
| dev | 16 | 6 | Used while building; optimistic by construction |
| test | 20 | 12 | Paraphrases and trick questions; guided iteration 3, so no longer independent |
| holdout | 12 | 6 | Frozen before iteration 3 and run once at the end: **the honest number** |

**Metrics**

- **Retrieval hit:** a correct page is among the retrieved chunks.
- **Citation hit:** a correct page is among the answer's citations.
- **Answer correct:** the expected value appears in the answer.
- **False refusal:** the app said "not found" although the answer exists.
- **Correct refusal:** the app said "not found" for an unanswerable question.

**Results on the holdout split, extractive mode (no LLM)**

| Retrieval hit | Citation hit | Answer correct | False refusals | Correct refusals |
|---|---|---|---|---|
| 11 / 12 | 6 / 12 | 7 / 12 | 1 / 12 | 6 / 6 |

Retrieval finds the right page for 11 of 12 unseen questions, and every unanswerable question is refused. Picking the best sentence without an LLM is the weak point. With an LLM, the right page is in its context for 11 of 12 questions, so answer quality should be higher. That has not yet been measured on a real LLM, so run `python eval/run_eval.py ollama --split holdout` or `... claude --split holdout` and record the result. The full before-and-after table for all splits is in the README.

### 9.3 Definition of done for any change

1. `pytest -q` passes (29 tests or more).
2. `python scripts/verify_metrics.py` reports every value verified.
3. `python eval/run_eval.py --split test` does not get worse. The holdout is not used for tuning.
4. The README failed-attempts log is updated if something didn't work.

## 10. Learning resources

**Core ideas used in this project**

| Topic | Resource | Used in |
|---|---|---|
| Retrieval-augmented generation | Lewis et al., 2020, "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks", https://arxiv.org/abs/2005.11401 | Whole design |
| BM25 | Robertson and Zaragoza, 2009, "The Probabilistic Relevance Framework: BM25 and Beyond" | `build_index.py`, `retrieve.py` |
| Information retrieval basics | Manning, Raghavan and Schütze, *Introduction to Information Retrieval* (free online, Stanford NLP group) | Tokenising, stemming, IDF |
| Reciprocal Rank Fusion | Cormack, Clarke and Büttcher, SIGIR 2009, "Reciprocal Rank Fusion outperforms Condorcet and individual rank learning methods" | `retrieve.py` |
| Sentence embeddings | Sentence-Transformers documentation, https://www.sbert.net | `build_index.py` |
| BGE embedding model | https://huggingface.co/BAAI/bge-small-en-v1.5 | `config.py` |
| Latent semantic analysis | scikit-learn user guide, "Truncated SVD and latent semantic analysis" | LSA fallback |

**Tools**

| Tool | Documentation |
|---|---|
| Claude API | https://platform.claude.com/docs |
| Ollama | https://ollama.com and https://github.com/ollama/ollama |
| Streamlit | https://docs.streamlit.io |
| Plotly for Python | https://plotly.com/python/ |
| pypdfium2 | https://pypdfium2.readthedocs.io |
| rank-bm25 | https://github.com/dorianbrown/rank_bm25 |
| pytest | https://docs.pytest.org |
| Mermaid (diagrams in these docs) | https://mermaid.js.org |

**Domain background**

- How to read an Indian annual report: the Directors' Report, Management Discussion and Analysis, and the Business Responsibility and Sustainability Report (BRSR, required by SEBI for large listed companies). Attrition and headcount figures are often in the BRSR section.
- Ind AS (Indian Accounting Standards) and the difference between standalone and consolidated statements.
- Indian number formatting: ₹2,67,021 crore equals ₹267,021 crore; 1 crore equals 10 million.

**Suggested learning path:** read section 8 of this document, then run `python src/answer.py "What was TCS's operating margin?"` and read `src/answer.py` from the top. Each module begins with a docstring that explains its concept.

## 11. Implementation roadmap

### 11.1 Completed iterations

```mermaid
timeline
    title Build history
    Iteration 1 : Page-by-page extraction : Hybrid retrieval : Grounded answers with citations : Verified chart : First evaluation
    Iteration 2 : Local LLM with Ollama : Multi-metric dashboard : Compare all three
    Iteration 3 : Number grounding : Query expansion : Scope rules : Printed page labels : 72-question eval with holdout
    Iteration 4 : Cite every sentence : Mixed-company refusals : Clean-clone setup : Integration tests
    Iteration 5 : Visual redesign : Colour-blind-safe palette : Answer cards and citation chips
    Generalised : Corpus files and sector packs : Metric extraction with proof : Normalisation : FAISS and reranker : Trends and upload
```

| Iteration | Goal | Main changes | Outcome |
|---|---|---|---|
| 0. Analysis | Understand the brief and the data | Read the rubric; checked that the PDFs are machine-readable; found the FY naming mismatch | Plan agreed |
| 1. Core RAG | Meet R1 and R2 | `ingest.py`, `build_index.py`, `retrieve.py`, `answer.py`, `metrics.csv`, `verify_metrics.py`, Streamlit app | Working increment |
| 2. Bonus features | Score bonus points; run offline | Ollama backend, dashboard tab, "compare all three" tab | Runs fully offline |
| 3. Robustness | Fewer false refusals, no wrong numbers | Number grounding, thesaurus and stemming, scope and year rules, printed page labels, dev/test/holdout eval, unit tests | Test-split false refusals fell from 6 to 0 |
| 4. Review fixes | Close gaps found in a code review | Per-sentence citations, mixed-company refusals, `RAG_LLM` default, `ant` profile detection, clean-clone ingest, integration tests | 29 tests pass |
| 5. Presentation | Make it clear and attractive | Hero banner, KPI cards with page tags, thin-bar charts, answer and refusal cards, theme | Released on `main` |
| 6. Generalised | Any company, sector and year | Corpus YAML, sector packs, automatic metric extraction with verification and XBRL check, normalisation, robust ingestion with OCR, FAISS and reranker, peer groups, trends, upload tab, sector evaluation. See the [generalisation guide](GENERALISATION.md). | Branch `generalized`; original scores held, 45 tests pass |

### 11.2 Possible next steps

| Priority | Improvement | Expected benefit |
|---|---|---|
| High | Run the holdout evaluation with Claude and Ollama and publish the numbers | Honest measure of LLM answer quality |
| High | Fill in the source register (exact URLs, download dates) and team contributions | Full marks on documentation items |
| Medium | Measure the cross-encoder reranker and the LLM metric extractor on a machine that can load them | Both are built but only mock-tested |
| Medium | Layout-aware table parsing (pdfplumber or Camelot) | Cleaner numbers from multi-level financial tables |
| Medium | Claim-to-metric check (does the number belong to the metric the sentence names?) | Closes the known gap in number grounding |
| Medium | Raise rule extraction on real reports above 9/15 | Fewer values to review by hand |
| Low | pgvector behind `VectorStore` | One shared corpus server for many users |

## 12. Risks, limitations and mitigations

| Risk or limitation | Impact | Mitigation |
|---|---|---|
| Number grounding proves a number is on the cited page, not that it is the right metric | A sentence could cite a real number from the wrong row of a table | Documented; claim-to-metric check is on the roadmap; evidence is shown for the user to check |
| Small local models follow citation rules less reliably | More refusals in Ollama mode | Uncited answers become refusals rather than wrong answers |
| Operating margin is defined differently by each company | Misleading comparison | Definition differences are shown next to the chart |
| PDF text extraction loses table structure | Numbers out of context | Page-bounded chunks; the user sees the quote and page |
| Printed page numbers are unreliable on spreads | Wrong page label | Printed numbers are shown only when 3 neighbouring pages agree; PDF page is always shown |
| The embedding model may not download | Weaker semantic search | Automatic LSA fallback |
| The evaluation set is small (72 questions) | Results have wide error bars | Holdout split kept separate; numbers reported with their split |

---

## Appendix A. Student and contributor guidelines

These guidelines are for team members, students learning from this repository, and anyone who extends it.

### A.1 Academic integrity and honesty

1. **Every number needs a source.** Never type a figure into `data/metrics.csv` without the exact quote and PDF page, and always run `python scripts/verify_metrics.py` afterwards.
2. **Never tune on the holdout.** The holdout split measures how the system does on questions it has never seen. If you look at its failures and then change the code, it stops being honest. Write a new holdout instead.
3. **Report failures, not just successes.** Add anything that didn't work to the README's "Record of failed attempts". Judges value an honest log.
4. **Disclose AI assistance.** Say which parts an AI assistant helped with, and how you checked its output. The README has a disclosure section.
5. **Credit others' work.** Cite papers, libraries and code you reuse (section 10 and REPORT.md item 7).

### A.2 Working with the code

1. Create a virtual environment and install `requirements.txt`. Don't install packages globally.
2. Read the docstring at the top of a module before changing it. Each one explains the concept it implements.
3. Keep modules small and single-purpose. New logic goes in `src/`, not in `app.py`.
4. After changing `src/textutil.py` or `src/ingest.py`, rebuild the index with `python src/build_index.py`, because the stored tokens depend on that code.
5. Add a test for every bug you fix. Tests are in `tests/`.
6. Never commit API keys. Use environment variables or `ant auth login`.

### A.3 Git workflow

1. Create a branch for each change: `git checkout -b feature/short-name`.
2. Write commit messages in the imperative mood: "Add reranker", not "Added reranker".
3. Run `pytest -q` before you push.
4. Open a pull request and describe what changed and how you tested it. See [CONTRIBUTING.md](../CONTRIBUTING.md).

### A.4 Presenting the project

1. Start with the problem and a live demo: the 3 answerable and 2 unanswerable questions in section 5.
2. Click a citation chip and show the quoted evidence, so the judges see the page behind the answer.
3. Show the traceability table under the chart and point out the operating-margin definition note.
4. Quote the holdout numbers, not the dev numbers, and explain why.
5. Be ready to explain chunking, BM25, embeddings, RRF and the refusal gates in one sentence each (see Appendix B).

### A.5 Team contributions

Each member writes three sentences about what they did in the README's "Team contributions" section: what they built, a decision they made, and how they checked it.

## Appendix B. Glossary

| Term | Meaning |
|---|---|
| RAG | Retrieval-augmented generation: find relevant passages first, then let a language model answer only from them |
| Chunk | A short piece of text (here up to 220 words from a single page) that is indexed and retrieved as one unit |
| Overlap | Words shared between neighbouring chunks, so a sentence on a boundary is not lost |
| Token | A word or word-piece after cleaning, for example `attrition` |
| Stemming | Cutting words to a common root so "approve" and "approved" match |
| Stop words | Very common words ("the", "what") ignored by search |
| BM25 | A keyword-ranking formula that rewards rare words that appear in a passage |
| IDF | Inverse document frequency: how rare a word is across all chunks; rare words count more |
| Embedding | A list of numbers that represents the meaning of a text, so similar meanings are close together |
| bge-small | A small, accurate open-source embedding model from BAAI |
| LSA | Latent semantic analysis: an older, offline way to make embeddings from word counts |
| Cosine similarity | How close two embeddings are, from -1 to 1 |
| Hybrid retrieval | Combining keyword search and embedding search |
| RRF | Reciprocal Rank Fusion: combines rankings by adding 1 / (60 + rank) from each |
| Coverage | The share of a question's important words (or synonyms) found together in the best passage |
| Refusal gate | A check that stops the system answering when the evidence is too weak |
| Grounding | Checking that what the answer says is actually in the cited source |
| Citation hit | The answer cites a page that really contains the answer |
| Holdout set | Test questions kept aside and used once, to measure honestly |
| LLM | Large language model, such as Claude or Qwen |
| Ollama | Software that runs open LLMs on your own computer |
| Extractive answer | An answer made of sentences copied verbatim from the source |
| PDF page vs printed page | The page number your viewer shows vs the number printed on the page |
| Consolidated | Figures for the company and all its subsidiaries together |
| Crore | 10 million (1,00,00,000) |
| BRSR | Business Responsibility and Sustainability Report, a SEBI-required section of the annual report |

## Appendix C. Data dictionary

### C.1 `data/pages.jsonl` (one JSON object per PDF page, 1,230 rows)

| Field | Type | Example | Meaning |
|---|---|---|---|
| `company` | string | `TCS` | Company name |
| `title` | string | `TCS Integrated Annual Report 2025-26` | Report title |
| `fy` | string | `FY2025-26` | Fiscal year |
| `page` | integer | `37` | PDF page number, starting at 1 |
| `spread` | boolean | `false` | True if the PDF page is a two-page spread |
| `printed` | integer or null | `66` | Printed page number, when detected reliably |
| `text` | string | | Cleaned page text |

### C.2 `data/chunks.jsonl` (one JSON object per chunk, 3,594 rows)

| Field | Type | Example | Meaning |
|---|---|---|---|
| `id` | string | `TCS-p37-c1` | Company, page and chunk number |
| `company`, `title`, `fy`, `page`, `printed` | | | Copied from the page |
| `text` | string | | Up to 220 words of the page |

### C.3 `data/metrics.csv` (15 rows: 5 metrics × 3 companies)

| Column | Example | Meaning |
|---|---|---|
| `company` | `TCS` | Company |
| `metric` | `Revenue from operations (consolidated)` | Metric name |
| `value` | `267021` | Value, without thousands separators |
| `unit` | `INR crore` | Unit (`INR crore`, `%`, `employees`) |
| `fiscal_year` | `FY2025-26` | Fiscal year |
| `page` | `37` | PDF page where the quote appears |
| `quote` | `On a consolidated basis, the revenue from operations for FY 2026 was ₹2,67,021 crore` | Exact text from that page |
| `note` | | Definition differences, if any |

### C.4 `data/index/`

| File | Content | In git |
|---|---|---|
| `bm25.pkl` | BM25 index of all chunk tokens | No, rebuilt by `build_index.py` |
| `embeddings.npy` | One vector per chunk | No |
| `lsa.pkl` | LSA model (only when bge-small is unavailable) | No |
| `backend.txt` | `st` (sentence-transformers) or `lsa` | No |

### C.5 `eval/questions.json`

| Field | Example | Meaning |
|---|---|---|
| `q` | `What was TCS's consolidated revenue from operations in FY 2026?` | Question |
| `company` | `TCS` | Company the question is about |
| `gold_pages` | `[9, 25, 37]` | PDF pages that contain the answer |
| `expected` | `["267021", "2,67,021"]` | Acceptable answer strings |
| `split` | `dev` | `dev`, `test` or `holdout` |
| `answerable` | `true` | False for questions that must be refused |

## Appendix D. Configuration reference

| Setting | Where | Default | Effect |
|---|---|---|---|
| `RAG_LLM` | Environment variable | `auto` | Default answer engine: `auto`, `claude`, `ollama` or `extractive`. The sidebar can override it. |
| `RAG_LLM_MODEL` | Environment variable | `claude-opus-5-5` | Claude model name |
| `ANTHROPIC_API_KEY` | Environment variable | none | Claude API key; not needed after `ant auth login` |
| `OLLAMA_HOST` | Environment variable | `http://localhost:11434` | Ollama server address |
| `OLLAMA_MODEL` | Environment variable | `qwen2.5:7b-instruct` | Local model; if it isn't installed, another size of the same family (for example `qwen2.5:3b-instruct`) is used |
| `CHUNK_WORDS`, `CHUNK_OVERLAP` | `src/config.py` | 220, 50 | Chunk size; rebuild the index after changing |
| `EMBED_MODEL` | `src/config.py` | `BAAI/bge-small-en-v1.5` | Embedding model |
| `MIN_COVERAGE` | `src/answer.py` | 0.6 | Evidence needed before answering; higher means more refusals |
| `MIN_SENTENCE_COVERAGE` | `src/answer.py` | 0.6 | Same, for each extractive sentence |
| `REPORT_YEARS` | `src/answer.py` | 2021 to 2027 | Years treated as in scope |
| Theme | `.streamlit/config.toml` | Light | App colours and font |

## Appendix E. Requirements traceability matrix

| Requirement | Implemented in | Verified by |
|---|---|---|
| FR-1, FR-2 | `src/ingest.py` (`extract_pages`, `clean`) | `tests/test_core.py::test_currency_normalised`, `test_indian_commas_removed` |
| FR-3 | `src/ingest.py` (`chunk_pages`) | Every chunk id carries one page |
| FR-4 | `src/ingest.py` (`add_printed_labels`) | Manual spot checks |
| FR-5 | `src/ingest.py` (`main`) | `tests/test_integration.py::test_ingest_without_pdfs_points_to_committed_data` |
| FR-6 to FR-8, FR-10 | `app.py` (Dashboard and Compare a metric tabs) | Screenshots in `docs/screenshots/` |
| FR-9 | `scripts/verify_metrics.py` | `tests/test_core.py::test_metrics_verified` |
| FR-11, FR-12 | `src/answer.py` (`answer`, `_llm_answer`) | `test_llm_valid_citation_kept`, `test_llm_uncited_sentence_removed` |
| FR-13 | `src/answer.py` (gates 1 and 2) | `test_llm_not_found_respected`, eval correct refusals |
| FR-14 | `src/answer.py` (`scope_check`) | `test_scope_refusals`, `test_mixed_company_questions_refused` |
| FR-15 | `src/answer.py` (`ground_numbers`) | `test_wrong_number_removed`, `test_llm_wrong_number_refused` |
| FR-16 | `src/answer.py` (`compare`) | `test_compare_returns_one_answer_per_company` |
| FR-17 | `src/llm.py` | `test_env_var_sets_default_backend`, `test_ant_profile_detected` |
| FR-18 | `app.py` (`render_answer`, evidence expander) | Screenshots |
| Retrieval quality | `src/retrieve.py` | `test_retrieval_finds_gold_page_and_stays_in_company`, `eval/run_eval.py` |
