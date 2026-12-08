"""Step 4: hybrid retrieval with metadata filters and reranking.

Pipeline for one question:
  1. Detect which companies the question is about, using the aliases in the
     corpus file.  If it names one company we search only that company's
     chunks, which removes a whole class of wrong-company citations.  If it
     names none or several, we retrieve the top hits *per company* so every
     company gets evidence (otherwise one verbose report can crowd out the
     others).  Callers can also filter by fiscal year and sector.
  2. Rank with BM25 (sparse matrix) and with dense vectors (FAISS)
     separately, inside the filtered subset.
  3. Merge the two rankings with Reciprocal Rank Fusion (RRF):
         score(chunk) = sum over rankers of 1 / (60 + rank)
     RRF only uses ranks, so we never have to calibrate BM25 scores
     (0..40) against cosine scores (0..1).
  4. Rerank the best fused candidates (cross-encoder, or a lexical
     proximity score) - see rerank.py.
  5. Compute an evidence "coverage" score used by the refusal gate.

Author: Sadique
"""
import json
import pickle
import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

import rerank
from config import ALIASES, CHUNKS_FILE, COMPANIES, EMBED_MODEL, INDEX_DIR
from search_index import VectorStore
from textutil import expand_query, tokenize

RRF_K = 60
RERANK_POOL = 30        # fused candidates per company that the reranker looks at
RERANK_WEIGHT = 0.5     # how much the reranker can move a candidate (0 = RRF only)


@dataclass
class Hit:
    chunk: dict
    score: float
    bm25_rank: int
    dense_rank: int


class Retriever:
    def __init__(self):
        with open(CHUNKS_FILE) as f:
            self.chunks = [json.loads(line) for line in f]
        with open(INDEX_DIR / "bm25.pkl", "rb") as f:
            self.bm25 = pickle.load(f)
        self.store = VectorStore(np.load(INDEX_DIR / "embeddings.npy"))
        self.backend = (INDEX_DIR / "backend.txt").read_text().strip()
        if self.backend == "st":
            from sentence_transformers import SentenceTransformer
            self.encoder = SentenceTransformer(EMBED_MODEL)
        else:
            with open(INDEX_DIR / "lsa.pkl", "rb") as f:
                self.encoder = pickle.load(f)
        self.meta = {k: np.array([c.get(k, "") for c in self.chunks]) for k in ("company", "fy", "sector")}

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def detect_companies(q: str):
        ql = q.lower()
        found = [c for c, names in ALIASES.items()
                 if any(re.search(rf"\b{re.escape(n)}\b", ql) for n in names)]
        return found or list(COMPANIES)

    def embed_query(self, q: str):
        if self.backend == "st":
            # bge models are trained with this instruction prefix for queries
            return self.encoder.encode(
                ["Represent this sentence for searching relevant passages: " + q],
                normalize_embeddings=True)[0]
        return self.encoder.transform([q])[0]

    def subset(self, company, years=None, sectors=None):
        m = self.meta["company"] == company
        if years:
            m &= np.isin(self.meta["fy"], list(years))
        if sectors:
            m &= np.isin(self.meta["sector"], list(sectors))
        return np.flatnonzero(m)

    # ------------------------------------------------------------------- main
    def search(self, question: str, k_single: int = 16, k_multi: int = 6, pool: int = 60,
               companies: list | None = None, years=None, sectors=None):
        companies = companies or self.detect_companies(question)
        qtoks, syn = expand_query(question)          # original words + thesaurus synonyms
        extra = [t for t in qtoks if t not in tokenize(question)]
        bm25_all = self.bm25.get_scores(qtoks)
        qvec = self.embed_query(question + (" " + " ".join(extra) if extra else ""))

        terms = set(qtoks)
        weights = {t: max(self.bm25.idf.get(t, 0.0), 0.0) for t in terms}
        k = k_multi if len(companies) > 1 else k_single
        hits = []
        for c in companies:
            idx = self.subset(c, years, sectors)
            if not len(idx):
                continue
            b_order = idx[np.argsort(-bm25_all[idx])][:pool]
            d_order = self.store.search(qvec, pool, ids=idx)
            b_rank = {int(i): r for r, i in enumerate(b_order)}
            d_rank = {int(i): r for r, i in enumerate(d_order)}
            fused = {i: (1 / (RRF_K + b_rank.get(i, pool * 2)) + 1 / (RRF_K + d_rank.get(i, pool * 2)))
                     for i in set(b_rank) | set(d_rank)}
            cand = sorted(fused, key=fused.get, reverse=True)[:max(RERANK_POOL, k)]
            rs = rerank.rerank_scores(question, terms, weights, [self.chunks[i]["text"] for i in cand])
            if rs is not None and RERANK_WEIGHT > 0:
                # turn reranker scores into ranks and fuse them like a third ranker
                order = np.argsort(-np.asarray(rs))
                r_rank = {cand[j]: r for r, j in enumerate(order)}
                for i in cand:
                    fused[i] += RERANK_WEIGHT / (RRF_K + r_rank[i])
                cand.sort(key=fused.get, reverse=True)
            for i in cand[:k]:
                hits.append(Hit(self.chunks[i], fused[i], b_rank.get(i, -1), d_rank.get(i, -1)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits, companies

    def coverage(self, question: str, hits) -> float:
        """Share of the question's informative words found in the evidence.

        A question about "dividend paid to Elon Musk" retrieves dividend
        chunks, but "elon" and "musk" are nowhere in them -> low coverage ->
        we refuse instead of letting the LLM improvise.
        """
        ignore = {c.lower() for c in COMPANIES} | {t for v in ALIASES.values() for n in v for t in tokenize(n)}
        _, syn = expand_query(question)
        q = [t for t in set(tokenize(question)) if t not in ignore and len(t) > 2]
        if not q:
            return 1.0
        # IDF-weighted, and measured on the single best chunk: the key terms
        # must appear TOGETHER, not scattered over 12 unrelated passages.
        # A term also counts as covered if one of its thesaurus synonyms is there.
        idf = self.bm25.idf
        w = {t: max(idf.get(t, 8.0), 0.5) for t in q}
        best = 0.0
        for h in hits:
            ev = set(tokenize(h.chunk["text"]))
            got = sum(w[t] for t in q if t in ev or syn.get(t, set()) & ev)
            best = max(best, got / sum(w.values()))
        return best

    def in_vocabulary(self, word: str) -> bool:
        toks = tokenize(word)
        return bool(toks) and all(t in self.bm25.idf for t in toks)


@lru_cache(maxsize=1)
def get_retriever() -> Retriever:
    return Retriever()
