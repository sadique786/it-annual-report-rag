"""Second-stage reranking of the fused candidates.

Cross-encoder (when available): reads the question and a passage TOGETHER,
so it can tell "attrition rate was 13.7%" from "attrition policy" much
better than BM25 or embeddings, which score them separately.  Needs the
model download (config.RERANK_MODEL); it is loaded once and cached.

Lexical (always available): rewards passages where the question's rare
words (IDF-weighted, synonyms counted) appear CLOSE together, in one
window of ~40 words.  Cheap, no model, and a good tie-breaker.

Choose with RAG_RERANK = auto | cross | lexical | off  (default auto:
cross-encoder if it loads, else lexical).

Author: Sadique
"""
import os
from functools import lru_cache

from config import RERANK_MODEL
from textutil import tokenize

MODE = os.environ.get("RAG_RERANK", "auto").lower()


@lru_cache(maxsize=1)
def _cross_encoder():
    if MODE not in ("auto", "cross"):
        return None
    try:
        from sentence_transformers import CrossEncoder
        return CrossEncoder(RERANK_MODEL)
    except Exception:
        return None


def backend() -> str:
    if MODE == "off":
        return "off"
    return "cross-encoder" if _cross_encoder() is not None else "lexical"


def lexical_scores(terms, weights, texts, window=40):
    out = []
    for text in texts:
        toks = tokenize(text)
        pos = [i for i, t in enumerate(toks) if t in terms]
        best, j = 0.0, 0
        for i in range(len(pos)):          # sliding window over matched positions
            while pos[i] - pos[j] > window:
                j += 1
            best = max(best, sum(weights.get(t, 0) for t in {toks[p] for p in pos[j:i + 1]}))
        out.append(best)
    return out


def rerank_scores(question, terms, weights, texts):
    """Return a relevance score per text (higher is better), or None if off."""
    if MODE == "off" or not texts:
        return None
    ce = _cross_encoder()
    if ce is not None:
        return [float(s) for s in ce.predict([(question, t) for t in texts])]
    return lexical_scores(terms, weights, texts)
