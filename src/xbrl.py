"""Read facts from an XBRL instance document for cross-checking.

Indian listed companies file their financial results with the exchanges in
XBRL (Ind AS taxonomy).  If you download a company's instance file and save
it as <data_dir>/xbrl/<Company>.xml, extract_metrics.py compares the money
values it read from the annual report text with the XBRL facts and sends
any mismatch to the review list.

We only rely on the parts every XBRL instance has: <context> elements with a
period, and facts whose contextRef points to one.  Element names are matched
by local name (namespace ignored), so the tag lists live in packs/*.yaml.
Contexts with dimensions (segments, scenarios) are skipped, so a segment's
revenue is never mistaken for the total.

Author: Sadique
"""
import xml.etree.ElementTree as ET
from pathlib import Path


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def load_facts(path: Path, period_end: str = "") -> dict:
    """{(element_local_name, period_end_date): float value} for whole-entity, duration contexts."""
    path = Path(path)
    if not path.exists():
        return {}
    root = ET.parse(path).getroot()
    contexts = {}
    for ctx in root.iter():
        if _local(ctx.tag) != "context":
            continue
        if any(_local(e.tag) in ("segment", "scenario") for e in ctx.iter()):
            continue
        end = next((e.text for e in ctx.iter() if _local(e.tag) in ("endDate", "instant")), None)
        if end:
            contexts[ctx.get("id")] = end.strip()
    facts = {}
    for el in root.iter():
        ref = el.get("contextRef")
        if ref in contexts and el.text and el.text.strip():
            try:
                facts[(_local(el.tag), contexts[ref])] = float(el.text.strip())
            except ValueError:
                continue
    return facts
