"""Tiny tokenizer shared by indexing and querying (they MUST match).

Author: Sadique
"""
import re

STOP = set("""a an the of and or to in on for by with at from as is are was were be been
it its this that these those what which who whom how does did do has have had
their there than then into about over under per across vs versus between
compare comparison company companies report reports annual fy fiscal year
main key major primary important identified described mentioned stated disclosed reported
give list tell show explain summarise summarize much many any all some during were was its
""".split())


# Normalise the many ways reports write currencies and common synonyms so
# the question "revenue in US dollars" matches "US$ 13,840 million".
NORMALISE = [
    (r"us\s?\$|\$|\busd\b|\bdollars?\b", " usd "),
    (r"₹|\binr\b|\brupees?\b|\brs\.?(?=\s)", " inr "),
    (r"\bhead\s?count\b|\bworkforce\b", " employees headcount "),
    (r"\bturnover rate\b|\battrition rate\b", " attrition "),
]


def tokenize(text: str):
    text = text.lower()
    for pat, rep in NORMALISE:
        text = re.sub(pat, rep, text)
    toks = re.findall(r"[a-z0-9][a-z0-9.%,]*[a-z0-9%]|[a-z0-9]", text.lower())
    toks = [t.replace(",", "") for t in toks]
    return [t for t in toks if t not in STOP]
