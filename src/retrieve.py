"""Step 4: hybrid retrieval.

Pipeline for one question:
  1. Detect which companies the question is about ("TCS", "Infosys and HCL").
     If it names one company we search only that company's chunks, which
     removes a whole class of wrong-company citations.  If it names none or
     asks to compare, we retrieve the top hits *per company* so every
     company gets evidence (otherwise one verbose report can crowd out the
     others).
  2. Rank with BM25 and with dense vectors separately.
  3. Merge the two rankings with Reciprocal Rank Fusion (RRF):
         score(chunk) = sum over rankers of 1 / (60 + rank)
     RRF only uses ranks, so we never have to calibrate BM25 scores
     (0..40) against cosine scores (0..1).
  4. Compute an evidence "coverage" score used by the refusal gate.

Author: Sadique
"""
import json
import pickle
import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from config import CHUNKS_FILE, COMPANIES, EMBED_MODEL, INDEX_DIR
from textutil import expand_query, tokenize

ALIASES = {
    "TCS": ["tcs", "tata consultancy"],
    "Infosys": ["infosys", "infy"],
    "HCLTech": ["hcltech", "hcl tech", "hcl technologies", "hcl"],
}
RRF_K = 60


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
        self.vecs = np.load(INDEX_DIR / "embeddings.npy")
        self.backend = (INDEX_DIR / "backend.txt").read_text().strip()
        if self.backend == "st":
            from sentence_transformers import SentenceTransformer
            self.encoder = SentenceTransformer(EMBED_MODEL)
        else:
            with open(INDEX_DIR / "lsa.pkl", "rb") as f:
                self.encoder = pickle.load(f)
        self.company_idx = {c: np.array([i for i, ch in enumerate(self.chunks)
                                         if ch["company"] == c]) for c in COMPANIES}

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

    # ------------------------------------------------------------------- main
    def search(self, question: str, k_single: int = 16, k_multi: int = 6, pool: int = 60,
               companies: list | None = None):
        companies = companies or self.detect_companies(question)
        qtoks, _ = expand_query(question)          # original words + thesaurus synonyms
        extra = [t for t in qtoks if t not in tokenize(question)]
        bm25_all = self.bm25.get_scores(qtoks)
        dense_all = self.vecs @ self.embed_query(question + (" " + " ".join(extra) if extra else ""))

        hits = []
        for c in companies:
            idx = self.company_idx[c]
            b_order = idx[np.argsort(-bm25_all[idx])][:pool]
            d_order = idx[np.argsort(-dense_all[idx])][:pool]
            fused = {}
            b_rank = {int(i): r for r, i in enumerate(b_order)}
            d_rank = {int(i): r for r, i in enumerate(d_order)}
            for i in set(b_rank) | set(d_rank):
                fused[i] = (1 / (RRF_K + b_rank.get(i, pool * 2))
                            + 1 / (RRF_K + d_rank.get(i, pool * 2)))
            k = k_multi if len(companies) > 1 else k_single
            for i in sorted(fused, key=fused.get, reverse=True)[:k]:
                hits.append(Hit(self.chunks[i], fused[i],
                                b_rank.get(i, -1), d_rank.get(i, -1)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits, companies

    def coverage(self, question: str, hits) -> float:
        """Share of the question's informative words found in the evidence.

        A question about "dividend paid to Elon Musk" retrieves dividend
        chunks, but "elon" and "musk" are nowhere in them -> low coverage ->
        we refuse instead of letting the LLM improvise.
        """
        ignore = {c.lower() for c in COMPANIES} | {n for v in ALIASES.values() for n in v}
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


@lru_cache(maxsize=1)
def get_retriever() -> Retriever:
    return Retriever()
