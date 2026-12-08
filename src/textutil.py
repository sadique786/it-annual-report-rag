"""Tokenizer shared by indexing and querying (they MUST match), plus query expansion.

Three ideas live here:

1. Normalisation (both sides): currencies and fixed phrases are rewritten to
   one canonical token, e.g. "US$", "$", "dollars" -> "usd";
   "Chief Executive Officer" -> "ceo".

2. Light stemming (both sides): "auditors", "audits", "audited" -> "audit".
   A full stemmer (Porter) is overkill and mangles numbers/acronyms; we only
   strip common English suffixes from alphabetic words longer than 4 letters.

3. Query expansion (query side only): a small domain thesaurus maps the
   words people *ask* with to the words annual reports *write* with
   ("staff turnover" -> attrition, "make money" -> revenue/income).
   The expansion terms are added to the BM25 query and count as synonyms in
   the refusal gate, so a paraphrase is not mistaken for a missing fact.

Author: Sadique
"""
import re

STOP = set("""a an the of and or to in on for by with at from as is are was were be been
it its this that these those what which who whom how does did do has have had
their there than then into about over under per across vs versus between
compare comparison company companies report reports annual fy fiscal year
main key major primary important identified described mentioned stated disclosed reported
give list tell show explain summarise summarize much many any all some during were was its
end beginning incur incurred came come comes get got spend spent share proportion percentage portion
""".split())

NORMALISE = [
    (r"us\s?\$|\$|\busd\b|\bdollars?\b", " usd "),
    (r"₹|\binr\b|\brupees?\b|\brs\.?(?=\s)", " inr "),
    (r"\bhead\s?count\b|\bworkforce\b", " employees headcount "),
    (r"\bturnover rate\b|\battrition rate\b", " attrition "),
    (r"\bchief executive officer\b", " ceo "),
    (r"\bchief financial officer\b", " cfo "),
    (r"\bchief operating officer\b", " coo "),
    (r"\bchair(?:man|person|woman)?\b", " chairperson "),
    (r"\bearnings per (?:equity )?share\b", " eps "),
    (r"\btotal contract value\b", " tcv "),
    (r"\bgenerative ai\b|\bgen ?ai\b", " genai "),
]

# question word(s) -> words the reports use.  Loaded from the sector packs
# (packs/common.yaml + one file per sector in the corpus), so each sector
# brings its own vocabulary: "bad loans" -> gnpa for banks, "utilisation"
# -> capacity utilisation for manufacturers.  Keys are matched on the raw
# lower-cased question; values are appended to the query.
def _load_thesaurus():
    try:
        from config import PACKS
    except Exception:          # config unavailable (e.g. no corpus file): no expansion
        return []
    return [(s["ask"], s["means"]) for p in PACKS.values() for s in p.get("synonyms", [])]


THESAURUS = _load_thesaurus()


def _stem(t: str) -> str:
    if not t.isalpha() or len(t) <= 4:
        return t
    for suf, rep in (("ies", "y"), ("ing", ""), ("ed", ""), ("ors", "or"), ("ers", "er"),
                     ("es", "e"), ("s", "")):
        if t.endswith(suf) and len(t) - len(suf) >= 4:
            t = t[: -len(suf)] + rep
            break
    # drop a final "e" so approve / approved / approves all become "approv"
    return t[:-1] if t.endswith("e") and len(t) > 5 else t


def tokenize(text: str):
    text = text.lower()
    for pat, rep in NORMALISE:
        text = re.sub(pat, rep, text)
    toks = re.findall(r"[a-z0-9][a-z0-9.%,]*[a-z0-9%]|[a-z0-9]", text)
    toks = [_stem(t.replace(",", "")) for t in toks]
    return [t for t in toks if t not in STOP]


def expand_query(question: str):
    """Return (tokens, synonyms) where synonyms maps an original question
    token to the set of tokens that also count as 'covering' it."""
    base = tokenize(question)
    ql = question.lower()
    extra, syn = [], {}
    for pat, words in THESAURUS:
        m = re.search(pat, ql)
        if m:
            w = tokenize(words)
            extra += w
            for t in tokenize(m.group(0)):
                syn.setdefault(t, set()).update(w)
    return base + [w for w in extra if w not in base], syn
