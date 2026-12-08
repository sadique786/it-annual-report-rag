"""Put numbers on the same basis before comparing them.

  units      crore, lakh, million, billion, thousand -> one target scale
  currency   INR <-> USD using a rate YOU state in the corpus file
             (fx: {USD_INR: {rate: 85.5, date: 2026-03-31, source: ...}});
             the rate used is always shown.  No rate -> no conversion, and
             the row is flagged instead of silently mixed.
  periods    fiscal years ending in different months (Apr-Mar vs Jan-Dec)
             are aligned on the year the period ends, and flagged
  basis      consolidated and standalone figures are never mixed
  definitions metrics marked definition_varies in a pack carry a warning

Author: Sadique
"""
from datetime import date

import pandas as pd

SCALE = {"thousand": 1e3, "lakh": 1e5, "million": 1e6, "crore": 1e7, "billion": 1e9, "": 1.0}


def parse_unit(unit: str):
    """'INR crore' -> ('INR', 'crore');  '%' -> (None, '%');  'number' -> (None, 'number')."""
    parts = (unit or "").split()
    if len(parts) >= 2 and parts[0] in ("INR", "USD") and parts[1] in SCALE:
        return parts[0], parts[1]
    return None, unit


def fx_rate(fx: dict, src: str, dst: str):
    if src == dst:
        return 1.0, ""
    for key, inv in ((f"{src}_{dst}", False), (f"{dst}_{src}", True)):
        if key in (fx or {}) and fx[key].get("rate"):
            r = float(fx[key]["rate"])
            note = f"{key} {r:g} ({fx[key].get('source', 'stated in corpus file')}, {fx[key].get('date', 'date not given')})"
            return (1 / r if inv else r), note
    return None, f"no {src}/{dst} rate in the corpus file"


def convert(value, unit, target_currency="INR", target_scale="crore", fx=None):
    """Return (value, unit, note).  value is None if it can't be converted."""
    if str(unit).endswith("per share") and str(unit).split()[0] in ("INR", "USD"):
        cur = unit.split()[0]
        if cur == target_currency:
            return value, unit, ""
        rate, note = fx_rate(fx, cur, target_currency)
        if rate is None:
            return None, unit, note
        return value * rate, f"{target_currency} per share", f"converted at {note}"
    cur, scale = parse_unit(unit)
    if cur is None:                 # %, counts: nothing to convert
        return value, unit, ""
    notes = []
    v = value * SCALE[scale]
    if cur != target_currency:
        rate, note = fx_rate(fx, cur, target_currency)
        if rate is None:
            return None, unit, note
        v *= rate
        notes.append(f"converted at {note}")
    v /= SCALE[target_scale]
    if scale != target_scale:
        notes.append(f"{scale} -> {target_scale}")
    return v, f"{target_currency} {target_scale}", "; ".join(notes)


def period_label(period_end: str) -> str:
    """'2026-03-31' -> 'FY ending Mar 2026'."""
    try:
        d = date.fromisoformat(str(period_end))
        return f"FY ending {d.strftime('%b %Y')}"
    except ValueError:
        return str(period_end or "")


def comparable(rows: pd.DataFrame, packs: dict, target_currency="INR", target_scale="crore", fx=None):
    """rows: one metric, several companies (columns as in metrics_auto.csv).

    Returns (table, warnings).  The table gains value_norm, unit_norm, note_norm.
    Warnings list everything a reader must know before comparing the bars."""
    rows = rows.copy()
    warnings = []
    out = [convert(v, u, target_currency, target_scale, fx) for v, u in zip(rows["value"], rows["unit"])]
    rows["value_norm"] = [o[0] for o in out]
    rows["unit_norm"] = [o[1] for o in out]
    rows["note_norm"] = [o[2] for o in out]
    for (_, r), (v, _, note) in zip(rows.iterrows(), out):
        if v is None:
            warnings.append(f"{r['company']}: {r['unit']} can't be compared ({note}).")
        elif note:
            warnings.append(f"{r['company']}: {note}.")
    if "basis" in rows and rows["basis"].nunique() > 1:
        warnings.append("Mixes consolidated and standalone figures: "
                        + ", ".join(f"{c} ({b})" for c, b in zip(rows["company"], rows["basis"])) + ".")
    if "period_end" in rows:
        months = {str(p)[5:7] for p in rows["period_end"] if p}
        if len(months) > 1:
            warnings.append("Fiscal years end in different months ("
                            + ", ".join(f"{c}: {period_label(p)}" for c, p in zip(rows["company"], rows["period_end"]))
                            + "); values are aligned on the year the period ends.")
    units = set(rows["unit_norm"].dropna())
    if len(units) > 1:
        warnings.append(f"Units still differ after conversion: {', '.join(sorted(units))}.")
    metric_id = rows["metric_id"].iloc[0] if "metric_id" in rows and len(rows) else None
    for p in packs.values():
        for m in p.get("metrics", []):
            if m["id"] == metric_id and m.get("definition_varies"):
                warnings.append("Definitions differ between companies: " + m.get("definition", "check each note."))
                break
    for _, r in rows.iterrows():
        if isinstance(r.get("note"), str) and r["note"].strip():
            warnings.append(f"{r['company']}: {r['note']}")
    return rows, list(dict.fromkeys(warnings))
