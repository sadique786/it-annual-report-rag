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
| Results changed after editing `textutil.py` or a pack's synonyms | The index still has tokens from the old code | Rebuild with `python src/build_index.py` |
| `ModuleNotFoundError: No module named 'yaml'`, `'faiss'` or `'scipy'` | Requirements from before the generalised version | `pip install -r requirements.txt` |
| `TesseractNotFoundError`, or scanned pages come out empty | OCR needs the Tesseract program as well as the Python package | macOS `brew install tesseract`; Ubuntu `sudo apt install tesseract-ocr`; Windows: install from the UB Mannheim build and add it to PATH. Then re-run `ingest.py`. Without it, scanned pages are skipped and everything else works. |
| `Corpus 'x' not found` or the sidebar doesn't list my corpus | The corpus file isn't in `corpus/`, or the name has a typo | Put `x.yaml` in `corpus/`; `RAG_CORPUS` takes the name without `.yaml`, or a full path |
| A new corpus shows no charts | Metrics haven't been extracted for it | `RAG_CORPUS=x python src/extract_metrics.py`, then reload the app |
| A value shows as "can't be compared" | It is in another currency and the corpus file has no rate for that pair | Add the rate under `fx:` in the corpus file, for example `USD_INR: {rate: 85.0, date: 2025-12-31, source: RBI reference rate}` |
| Upload in ➕ Add a report fails, or finds nothing | The PDF is password-protected or damaged, or it is scanned and Tesseract isn't installed | The status box shows the output of the step that failed. Remove the password, or install Tesseract and upload again. |
| An automatic metric is wrong | The pack's pattern matched a nearby number | Check 🧾 Metrics & review; pin the right value in `metrics.csv` (curated rows win) or tighten the pack's `match`/`exclude` |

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
For the default corpus, the 15 core values were copied by hand with their exact quotes, and `scripts/verify_metrics.py` checks that each quote is on the stated page and contains the value. All 15 pass. Other values are extracted automatically. They are shown only if their quote is on the cited page and contains the number, and the Metrics & review tab says which is which. Automatic extraction got 9 of 15 core values right on the real reports and 30 of 30 on the synthetic ones, so review automatic values for a new corpus before relying on them.

**Can I compare operating margins directly?**
Only with care. TCS reports operating income over revenue, Infosys's figure comes from its key-ratio table, and HCLTech reports EBIT margin excluding a one-time labour-code charge. The app shows these notes next to the chart.

**How accurate is it?**
On 18 holdout questions it had never seen, retrieval found the right page for 11 of 12 answerable questions, and all 6 unanswerable questions were refused. See section 9 of the [project documentation](PROJECT_DOCUMENTATION.md#9-evaluation-criteria).

**Can I add another company, or a company from another sector?**
Yes. Use the ➕ Add a report tab, or add it to a corpus file. Banking, pharma, manufacturing and IT have sector packs; you can write a pack for any other sector. See the [generalisation guide](GENERALISATION.md).

**Are currency conversions official?**
They use whatever rate the corpus file states, and the app shows that rate, its date and its source next to every converted value. The synthetic corpus's 85 ₹/US$ is illustrative only.

**Why not use LangChain or a vector database?**
The vectors live in a FAISS index, which is a library rather than a server: it handles tens of thousands of chunks in memory, with filters by company, year and sector, and nothing to operate. A database such as pgvector becomes worth it when several people share one large corpus. Plain Python plus FAISS is fast, easy to explain and easy to debug.
