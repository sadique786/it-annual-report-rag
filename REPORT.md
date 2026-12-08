# REPORT: IT Annual Report Analyst (author: Sadique)

**1. Approach.** We extract the TCS, Infosys and HCLTech FY2025-26 annual reports one page at a time and split each page into overlapping 220-word chunks. Each chunk is indexed twice, with BM25 and with dense vectors, and the two rankings are fused with Reciprocal Rank Fusion. Claude answers only from the numbered chunks, and each `[S#]` is mapped back to company and page. The chart uses a hand-curated metrics table, and a script checks that every quote appears verbatim on its page.

**2. Tools.** Python, pypdfium2, rank-bm25, sentence-transformers (bge-small) or scikit-learn LSA, Claude (claude-opus-5-5) or local Ollama (qwen2.5), Streamlit, Plotly.

**3. Constraints.** One afternoon; 361-485-page PDFs with multi-column layouts and two-page spreads; possibly offline.

**4. Assumptions.** All three reports are FY2025-26 consolidated Ind AS figures, although the files are named FY25. PDF page numbers are the citation unit. Operating margin definitions differ between companies, and we disclose this rather than normalise it.

**5. Top design decisions.** (a) Page-bounded chunks, so every citation is exact. (b) Hybrid BM25 plus vectors, because financial questions mix exact numbers with paraphrase. (c) Company-aware retrieval that guarantees evidence for each company in comparisons. (d) Layered refusals and verification: scope rules, an evidence-coverage gate with synonyms, LLM NOT_FOUND, citation validation, and number grounding (every number must appear on its cited page). (e) Chart values hand-verified with exact quotes instead of LLM-extracted.

**6. AI-assistant support.** Claude helped scaffold modules and explain concepts. Its output was verified by `verify_metrics.py` (15/15 quotes found on their pages) and by `eval/run_eval.py` (72 questions, including an 18-question holdout frozen before the last iteration).

**7. Prior work.** The RAG pattern (Lewis et al., 2020), BM25 (Robertson), Reciprocal Rank Fusion (Cormack et al., 2009), and BGE embeddings (BAAI).

**8. Failed attempts.** The embedding download was blocked, so we added an LSA fallback. Garbled rupee glyphs needed normalising. A union-coverage refusal gate let off-scope questions through. k=4 retrieval missed 3 of 12 gold pages. "US dollars" did not match "US$". Filler words caused false refusals. Details are in the README.
