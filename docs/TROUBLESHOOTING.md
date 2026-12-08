# Troubleshooting and FAQ

**IT Annual Report Analyst** · Author: Sadique

## Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| `FileNotFoundError: ... data/index/bm25.pkl`, or the app says the index is missing | The search index hasn't been built yet | Run `python src/build_index.py` from the repository root |
| `ingest.py` says PDFs are missing | The PDFs are not in git | Nothing to fix: the extracted text is committed. Skip to `python src/build_index.py`. Download the PDFs only if you want to re-extract. |
| `ModuleNotFoundError: No module named 'config'` | A script was run from the wrong folder, or imported from outside `src/` | Run from the repository root: `python src/answer.py "..."` |
| `ModuleNotFoundError` for `streamlit`, `rank_bm25`, ... | The virtual environment isn't active | `source .venv/bin/activate` (Windows: `.venv\Scripts\activate`), then `pip install -r requirements.txt` |
| `build_index.py` prints "using LSA fallback" | The embedding model couldn't be downloaded (offline, firewall, or sentence-transformers not installed) | That's fine, the app still works. For better semantic search, connect to the internet and run it again. |
| `build_index.py` is slow the first time | It downloads bge-small (about 130 MB) and embeds 3,594 chunks | Wait 1 to 3 minutes; later runs use the cached model |
| The sidebar says "Extractive" although Ollama is installed | Ollama isn't running, or no model of the configured family is installed | Start the Ollama app (or `ollama serve`), then `ollama list` should show a `qwen2.5` model. Pull one with `ollama pull qwen2.5:3b-instruct`. |
| Ollama answers are slow | The model runs on your CPU or GPU | Use the 3B model, close other apps, or switch to Claude |
| Ollama mode refuses more than Claude | Small models often forget to cite every sentence, and uncited sentences are removed | Expected behaviour: a refusal is safer than an unchecked answer. Try Claude for comparison. |
| Claude mode fails with an authentication error | No valid credentials | Run `ant auth login`, or `export ANTHROPIC_API_KEY=...`, then restart the app |
| `Port 8501 is already in use` | Another Streamlit app is running | Stop it with Ctrl+C, or run `streamlit run app.py --server.port 8502` |
| The app looks unstyled or dark | Old browser cache, or `.streamlit/config.toml` is missing | Refresh the page; make sure `.streamlit/config.toml` exists |
| An answer looks wrong | Retrieval found a similar but different passage | Open "Show the quoted evidence" and check the page. Rephrase with the report's own words. |
| `verify_metrics.py` reports a failure | A quote in `data/metrics.csv` doesn't match its page text exactly | Copy the quote again from `data/pages.jsonl` for that page |
| Tests are skipped | The index isn't built | Run `python src/build_index.py`, then `pytest -q` |
| Results changed after editing `textutil.py` | The index still has tokens from the old code | Rebuild with `python src/build_index.py` |

## Frequently asked questions

**Do I need an API key?**
No. Without one, the app uses a local LLM through Ollama if it is running, or quotes the best sentences from the reports.

**Does my data leave my computer?**
In Ollama and extractive modes, no. In Claude mode, the question and the retrieved passages are sent to the Claude API.

**Why does it say "Not found in the reports" so often?**
It is designed to refuse when the evidence is weak, rather than guess. Questions about other companies, share prices, forecasts or years outside the reports are always refused. If a reasonable question is refused, rephrase it using the words a report would use, and name the company.

**Why do the page numbers not match the numbers printed on the pages?**
The app cites the PDF page number, which is what your viewer shows, so you can jump straight to it. Where it can be detected reliably, the printed number is shown in brackets: "p.56 (printed 85)".

**Why are the files named FY25 when the reports are for 2025-26?**
The download file names say FY25, but the cover of each report says 2025-26 (year ended 31 March 2026). The app goes by what the report says.

**Can I trust the numbers in the chart?**
Each value was copied by hand with its exact quote, and `scripts/verify_metrics.py` checks that the quote is on the stated page and contains the value. All 15 pass.

**Can I compare operating margins directly?**
Only with care. TCS reports operating income over revenue, Infosys's figure comes from its key-ratio table, and HCLTech reports EBIT margin excluding a one-time labour-code charge. The app shows these notes next to the chart.

**How accurate is it?**
On 18 holdout questions it had never seen, retrieval found the right page for 11 of 12 answerable questions, and all 6 unanswerable questions were refused. See section 9 of the [project documentation](PROJECT_DOCUMENTATION.md#9-evaluation-criteria).

**Can I add another company?**
Yes. See "Add a company" in the [developer guide](DEVELOPER_GUIDE.md#5-common-changes).

**Why not use LangChain or a vector database?**
There are only 3,594 chunks, which fit easily in memory. Plain Python is faster to run, easier to explain and easier to debug.
