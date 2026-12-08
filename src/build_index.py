"""Step 3: build two search indexes over the chunks.

1. BM25 (keyword / lexical).  Scores a chunk by how many of the query's
   words it contains, weighting rare words (e.g. "attrition", "TCV") far
   more than common ones ("the", "company").  Excellent for exact numbers,
   acronyms and names.  Weak on synonyms.

2. Dense embeddings (semantic).  A small transformer (bge-small, 384-dim)
   maps every chunk to a vector so that passages with similar *meaning*
   land near each other.  "staff turnover" finds "attrition".  We store
   normalised vectors, so cosine similarity is just a dot product.

   Fallback when the embedding model cannot be downloaded (e.g. offline
   hackathon Wi-Fi): LSA = TF-IDF + truncated SVD (300 dims).  SVD
   compresses words that co-occur in the same passages into shared
   "topic" dimensions, so it also captures some synonymy - the classic
   pre-transformer way of doing semantic search.

We persist both so the app starts in seconds.

Author: Sadique
"""
import json
import pickle
import sys

import numpy as np

from config import CHUNKS_FILE, EMBED_MODEL, INDEX_DIR
from textutil import tokenize


def load_chunks():
    with open(CHUNKS_FILE) as f:
        return [json.loads(line) for line in f]


def main():
    from search_index import SparseBM25
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        SentenceTransformer = None

    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    chunks = load_chunks()

    # Prefixing the company name makes "TCS attrition" match TCS chunks even
    # when the page text never repeats the company name.
    docs = [f"{c['company']} {c['text']}" for c in chunks]

    bm25 = SparseBM25([tokenize(d) for d in docs])
    with open(INDEX_DIR / "bm25.pkl", "wb") as f:
        pickle.dump(bm25, f)
    print("BM25 built", file=sys.stderr)

    try:
        model = SentenceTransformer(EMBED_MODEL)
        vecs = model.encode(docs, batch_size=64, show_progress_bar=True,
                            normalize_embeddings=True)
        backend = "st"
    except Exception as e:  # no internet / model not cached
        print(f"Embedding model unavailable ({type(e).__name__}); using LSA fallback",
              file=sys.stderr)
        vecs = build_lsa(docs)
        backend = "lsa"
    np.save(INDEX_DIR / "embeddings.npy", vecs.astype(np.float32))
    (INDEX_DIR / "backend.txt").write_text(backend)
    print(f"Dense vectors {vecs.shape} saved (backend={backend})", file=sys.stderr)


def build_lsa(docs):
    from sklearn.decomposition import TruncatedSVD
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import Normalizer

    tfidf = TfidfVectorizer(tokenizer=tokenize, lowercase=False, token_pattern=None, sublinear_tf=True,
                            min_df=2 if len(docs) >= 50 else 1, ngram_range=(1, 2), max_features=60000)
    X = tfidf.fit_transform(docs)
    # 300 dimensions for a full corpus; a small one (e.g. a single short report)
    # can't have more dimensions than it has chunks or terms.
    k = max(1, min(300, X.shape[0] - 1, X.shape[1] - 1))
    svd = TruncatedSVD(n_components=k, random_state=42)
    norm = Normalizer(copy=False)
    vecs = norm.fit_transform(svd.fit_transform(X))
    lsa = make_pipeline(tfidf, svd, norm)
    lsa.steps[0][1].stop_words_ = None   # drops ~140 MB of pruned-term bookkeeping
    with open(INDEX_DIR / "lsa.pkl", "wb") as f:
        pickle.dump(lsa, f)
    return vecs


if __name__ == "__main__":
    main()
