"""Search structures that scale to hundreds of reports.

SparseBM25   BM25 (Okapi, same formula as rank-bm25) stored as one sparse
             matrix.  rank-bm25 loops over every document in Python for
             every query word; here a query is one sparse matrix-vector
             product, so 100,000 chunks still score in milliseconds.

VectorStore  Dense vectors in FAISS (inner product on normalised vectors =
             cosine) with metadata filters: search only the chunks of
             given companies / fiscal years / sectors.  Falls back to numpy
             if FAISS isn't installed.

Author: Sadique
"""
import math
from collections import Counter

import numpy as np
from scipy import sparse


class SparseBM25:
    def __init__(self, corpus_tokens, k1=1.5, b=0.75, epsilon=0.25):
        self.k1, self.b = k1, b
        vocab = {}
        rows, cols, tfs = [], [], []
        dl = np.zeros(len(corpus_tokens), dtype=np.float32)
        df = Counter()
        for i, toks in enumerate(corpus_tokens):
            c = Counter(toks)
            dl[i] = len(toks)
            df.update(c.keys())
            for t, n in c.items():
                rows.append(i)
                cols.append(vocab.setdefault(t, len(vocab)))
                tfs.append(n)
        self.vocab = vocab
        n_docs = len(corpus_tokens)
        avgdl = dl.mean() if n_docs else 1.0
        tfs = np.array(tfs, dtype=np.float32)
        norm = k1 * (1 - b + b * dl[rows] / avgdl)
        w = tfs * (k1 + 1) / (tfs + norm)
        self.W = sparse.csr_matrix((w, (rows, cols)), shape=(n_docs, len(vocab)), dtype=np.float32).tocsc()
        idf = {t: math.log(n_docs - df[t] + 0.5) - math.log(df[t] + 0.5) for t in vocab}
        avg_idf = sum(idf.values()) / max(len(idf), 1)
        self.idf = {t: (v if v >= 0 else epsilon * avg_idf) for t, v in idf.items()}
        self._idf_vec = np.array([self.idf[t] for t in vocab], dtype=np.float32)
        self.n_docs = n_docs

    def get_scores(self, query_tokens):
        q = np.zeros(len(self.vocab), dtype=np.float32)
        for t in query_tokens:                       # repeated words count again, as in rank-bm25
            j = self.vocab.get(t)
            if j is not None:
                q[j] += self._idf_vec[j]
        return np.asarray(self.W @ q).ravel()


class VectorStore:
    def __init__(self, vecs: np.ndarray):
        self.vecs = np.ascontiguousarray(vecs, dtype=np.float32)
        try:
            import faiss
            self.faiss = faiss
            self.index = faiss.IndexFlatIP(self.vecs.shape[1])
            self.index.add(self.vecs)
        except ImportError:
            self.faiss = self.index = None

    @property
    def backend(self):
        return "faiss" if self.index is not None else "numpy"

    def search(self, qvec, k, ids=None):
        """Top-k chunk ids by cosine, optionally only among `ids`."""
        qvec = np.ascontiguousarray(qvec, dtype=np.float32).reshape(1, -1)
        if ids is not None and len(ids) == 0:
            return np.array([], dtype=np.int64)
        if self.index is None:
            pool = np.arange(len(self.vecs)) if ids is None else np.asarray(ids)
            s = self.vecs[pool] @ qvec[0]
            return pool[np.argsort(-s)[:k]]
        k = min(k, self.index.ntotal if ids is None else len(ids))
        params = None
        if ids is not None:
            params = self.faiss.SearchParameters(sel=self.faiss.IDSelectorBatch(np.asarray(ids, dtype=np.int64)))
        _, idx = self.index.search(qvec, k, params=params)
        return idx[0][idx[0] >= 0]
