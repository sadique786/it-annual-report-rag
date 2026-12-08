# User guide

**IT Annual Report Analyst** · Author: Sadique

This guide is for anyone who wants to run the app and use it. You don't need to know how the code works. For the design, see the [project documentation](PROJECT_DOCUMENTATION.md).

## 1. Install (about 5 minutes)

You need **Python 3.10 or newer** and **git**. Check with `python3 --version`.

```bash
git clone https://github.com/sadique786/it-annual-report-rag.git
cd it-annual-report-rag
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 2. Build the search index (once, 1 to 3 minutes)

```bash
python src/build_index.py
```

The extracted report text is already in the repository, so you don't need the PDFs. On the first run this downloads a small embedding model. If you are offline, it automatically uses a built-in fallback instead.

Optional check that every chart value is on its page:

```bash
python scripts/verify_metrics.py
```

## 3. Choose an answer engine (optional)

The app works without any AI model. It then quotes the best matching sentences from the reports. For written answers, set up one of these:

| Engine | Setup | Notes |
|---|---|---|
| **Local LLM (Ollama)** | Install Ollama from https://ollama.com, then `ollama pull qwen2.5:7b-instruct` (4.7 GB) or `ollama pull qwen2.5:3b-instruct` (1.9 GB, for 8 GB RAM) | Free, private, works offline. Keep Ollama running. |
| **Claude (cloud)** | `ant auth login`, or `export ANTHROPIC_API_KEY=...` | Best quality. Needs internet. |
| **Extractive** | Nothing | Quotes sentences verbatim with pages. |

The app picks the best available engine automatically. To choose a default, set `RAG_LLM` before starting, for example `RAG_LLM=ollama streamlit run app.py`.

## 4. Start the app

```bash
streamlit run app.py
```

Your browser opens at http://localhost:8501. To stop the app, press **Ctrl+C** in the terminal.

## 5. Using the app

### The sidebar

- **LLM backend:** switch between Auto, Claude, Local LLM and No LLM at any time. The box below it shows which engine is actually answering.
- **How every answer is checked:** a reminder of the four checks every answer goes through.

### 📈 Dashboard

![Dashboard](screenshots/redesign_dash.png)

- **Company cards** show revenue (with year-on-year growth), operating margin, employees and voluntary attrition. 🏆 marks the leader on each metric. For attrition, lower is better.
- The **grey tag** next to each value (for example `p.37`) is the PDF page where the number is printed.
- **All metrics side by side:** hover over any bar to see the exact quote and page.
- **Revenue per employee** is our own calculation from two reported figures. The table shows the formula and both source pages.

### 📊 Compare a metric

![Compare a metric](screenshots/redesign_metric.png)

1. Pick a metric from the list.
2. The chart shows each company's value, with its PDF page under the company name.
3. The card on the right gives the unit and fiscal year, and warns you where the companies define the metric differently (for example, operating margin).
4. The **Traceability** table lists the value, unit, fiscal year, page and exact quote for each company.

### 💬 Ask the reports

![Ask the reports](screenshots/redesign_qa.png)

1. Pick an example question or type your own, then press **Enter**.
2. A **green card** is an answer. Each chip under it (for example `TCS · p.56 (printed 85)`) is a page that supports it.
3. Open **Show the quoted evidence** to read the passage behind each citation.
4. Open **Retrieved evidence** to see every page the search found and the coverage score.
5. A **red card** means "Not found in the reports." It explains why, such as a company that isn't covered.

![A refusal](screenshots/redesign_ref.png)

If a yellow note appears under an answer, some sentences were removed because they had no citation or their numbers weren't on the cited page. The rest of the answer passed every check.

### 🆚 Compare all three

![Compare all three](screenshots/redesign_cmp.png)

Pick a topic or write a question **without naming a company**, for example "What was the voluntary attrition rate in FY 2026?". The app asks each report separately, so each column has its own evidence and its own "not found".

### 📚 Sources

Lists the three reports, their titles, fiscal year and file names.

## 6. Tips for good questions

| Do | Why |
|---|---|
| Name the company: "What was **TCS's** operating margin?" | The search then looks only in that report |
| Use the report's words where you know them: "voluntary attrition", "revenue from operations" | Exact terms match best, although common synonyms also work |
| Ask one thing at a time | Each part gets its own evidence |
| Mention the year as FY 2026 or fiscal 2026 | That is how the reports name the year |

| Expect "Not found" for | Why |
|---|---|
| Other companies (Wipro, Accenture, ...) | Only three reports are loaded |
| Share prices, targets, forecasts, buy or sell advice | Annual reports don't contain them, and the app won't guess |
| Years before 2021 or after 2027 | Outside what the reports cover |
| Anything the reports don't say | The app never answers from outside knowledge |

## 7. Demo script

| # | Question | What you should see |
|---|---|---|
| 1 | What was TCS's voluntary attrition in FY 2026? | 13.7%, cited to TCS p.56 |
| 2 | What was Infosys's consolidated revenue in fiscal 2026? | ₹1,78,650 crore, cited to Infosys p.78 |
| 3 | What dividend did Infosys recommend? | ₹25 per share final dividend, cited to Infosys p.244 |
| 4 | How many employees does Wipro have? | Not found (company not covered) |
| 5 | What will TCS's share price be next year? | Not found (share price and forecast) |

## 8. Understanding page numbers

- **p.56** is the PDF page number: the number your PDF viewer shows. Use it to jump straight to the page.
- **(printed 85)** is the number printed on the page itself. It appears only when the app can detect it reliably.

Something not working? See [Troubleshooting and FAQ](TROUBLESHOOTING.md).
