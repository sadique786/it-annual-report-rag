"""Streamlit front-end for any corpus of annual reports.

Tabs
  Dashboard        - KPI cards for a peer group, all shared metrics side by side,
                     a derived revenue-per-employee chart
  Compare a metric - one metric, normalised (units, currency, period, basis)
                     with every caveat stated and a traceability table      [R1]
  Trends           - every period a report discloses (incl. prior-year and
                     ten-year tables), per company
  Ask the reports  - grounded Q&A with citations / refusals                [R2]
  Compare companies- the same question answered per company, side by side
  Metrics & review - every extracted value with its proof status, and the
                     review list of candidates that failed verification
  Add a report     - upload a PDF; it is ingested, indexed and its metrics
                     extracted into your own corpus
  Sources          - the corpus file's report register

Design notes (from the data-viz method we followed):
  - Companies take categorical colours in corpus order, never by rank, from an
    8-slot palette validated for colour-blind separation.  Past 8 companies,
    or with "highlight" on, one company keeps its colour and the rest are grey.
  - Thin bars with 4px rounded ends, a hairline grid, value labels on bars,
    and a table view behind every chart.  Every number shows its PDF page.

Run:  streamlit run app.py            (RAG_CORPUS picks the starting corpus)
Author: Sadique
"""
import html
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yaml
from plotly.subplots import make_subplots

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
MUTED = "#c4c9d2"
INK, INK2, GRID, SURFACE = "#191919", "#666666", "#ececec", "#ffffff"
FONT = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
CORPORA = sorted(p.stem for p in (ROOT / "corpus").glob("*.yaml"))

st.set_page_config(page_title="Annual Report Analyst", page_icon="📊", layout="wide")


# ------------------------------------------------------------ corpus switch
def activate(corpus: str):
    """Point every module at a corpus file.  Modules read config at import, so
    we reload them in dependency order and drop cached indexes."""
    os.environ["RAG_CORPUS"] = corpus
    import config
    importlib.reload(config)
    for name in ("textutil", "search_index", "rerank", "retrieve", "llm", "answer", "normalize", "extract_metrics"):
        importlib.reload(importlib.import_module(name))
    importlib.import_module("retrieve").get_retriever.cache_clear()
    st.cache_data.clear()
    st.cache_resource.clear()


default_corpus = os.environ.get("RAG_CORPUS", "default")
if "corpus" not in st.session_state:
    st.session_state.corpus = default_corpus if default_corpus in CORPORA else "default"
    activate(st.session_state.corpus)

import config  # noqa: E402
import llm  # noqa: E402
from answer import answer, compare, page_ref  # noqa: E402
from extract_metrics import year_of  # noqa: E402
from normalize import comparable, period_label  # noqa: E402
from retrieve import get_retriever  # noqa: E402

COMPANIES, REPORTS, PACKS = config.COMPANIES, config.REPORTS, config.PACKS
COLORS = {c: PALETTE[i % len(PALETTE)] for i, c in enumerate(COMPANIES)}
METRIC_INFO = {m["id"]: m for p in PACKS.values() for m in p.get("metrics", [])}
# ------------------------------------------------------------------- styles
st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stTextInput input {{ font-family: {FONT}; }}
.block-container {{ padding-top: 1.6rem; max-width: 1320px; }}
.hero {{ background: linear-gradient(120deg, #0f1b33 0%, #1c2f55 60%, #24407a 100%);
        border-radius: 18px; padding: 28px 32px; color: #fff; margin-bottom: 18px; }}
.hero h1 {{ font-size: 2.0rem; font-weight: 700; margin: 0 0 6px 0; color: #fff; letter-spacing: -0.01em; padding: 0; }}
.hero p {{ color: #c9d3e6; margin: 0 0 14px 0; font-size: 0.98rem; }}
.chip {{ display: inline-flex; align-items: center; gap: 7px; background: rgba(255,255,255,0.10);
        border: 1px solid rgba(255,255,255,0.18); border-radius: 999px; padding: 4px 12px;
        margin: 0 8px 6px 0; font-size: 0.85rem; color: #fff; }}
.dot {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; flex: none; }}
.stat-row {{ display: flex; gap: 32px; margin-top: 12px; flex-wrap: wrap; }}
.stat-row div {{ color: #c9d3e6; font-size: 0.82rem; }}
.stat-row b {{ display: block; color: #fff; font-size: 1.3rem; font-weight: 600; }}
.card {{ background: {SURFACE}; border: 1px solid #e8eaee; border-radius: 14px; padding: 18px 20px;
        box-shadow: 0 1px 2px rgba(16,24,40,0.04); }}
.co-head {{ display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }}
.co-head .bar {{ width: 6px; height: 26px; border-radius: 3px; }}
.co-head span {{ font-size: 1.15rem; font-weight: 700; color: {INK}; }}
.kpi {{ display: flex; justify-content: space-between; align-items: baseline;
       padding: 10px 0; border-top: 1px solid #f0f1f4; }}
.kpi .lbl {{ color: {INK2}; font-size: 0.86rem; }}
.kpi .val {{ color: {INK}; font-size: 1.3rem; font-weight: 600; font-variant-numeric: tabular-nums; }}
.kpi .delta {{ color: #0f7b3d; font-size: 0.8rem; font-weight: 600; margin-left: 6px; }}
.pg {{ display: inline-block; background: #f2f4f7; color: {INK2}; border-radius: 6px; padding: 1px 6px;
      font-size: 0.72rem; margin-left: 8px; font-weight: 500; }}
.lead {{ font-size: 0.8rem; color: {INK2}; margin: 6px 0; }}
.answer {{ background: #f6fbf8; border: 1px solid #cfe9da; border-left: 4px solid #12a150;
          border-radius: 12px; padding: 16px 18px; color: {INK}; line-height: 1.6; }}
.refusal {{ background: #fff7f5; border: 1px solid #f6d4cc; border-left: 4px solid #d9472b;
           border-radius: 12px; padding: 14px 18px; color: {INK}; }}
.cite {{ display: inline-flex; align-items: center; gap: 6px; background: #fff; border: 1px solid #e3e6eb;
        border-radius: 999px; padding: 3px 10px; margin: 10px 6px 0 0; font-size: 0.8rem; color: {INK}; }}
.quote {{ color: {INK2}; font-size: 0.85rem; border-left: 3px solid #e3e6eb; padding: 2px 0 2px 10px; margin: 6px 0; }}
.section {{ font-size: 1.08rem; font-weight: 600; color: {INK}; margin: 22px 0 2px 0; }}
.sub {{ color: {INK2}; font-size: 0.86rem; margin-bottom: 8px; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 6px; border-bottom: 1px solid #e8eaee; }}
.stTabs [data-baseweb="tab"] {{ height: 44px; padding: 0 16px; border-radius: 10px 10px 0 0; font-weight: 500; }}
.stTabs [aria-selected="true"] {{ background: #eef3fc; }}
section[data-testid="stSidebar"] {{ background: #f7f8fa; }}
.engine {{ background: #fff; border: 1px solid #e3e6eb; border-radius: 10px; padding: 10px 12px;
          font-size: 0.85rem; color: {INK}; }}
</style>
""", unsafe_allow_html=True)




# ------------------------------------------------------------------- data
@st.cache_data
def load_metrics(corpus: str) -> pd.DataFrame:
    """Curated rows (hand-verified) + automatically extracted rows that passed
    verification.  Curated wins for the same company, metric and period."""
    frames = []
    if config.METRICS_FILE.exists():
        cur = pd.read_csv(config.METRICS_FILE)
        if "metric_id" in cur:
            cur["period"] = cur["fiscal_year"].map(year_of)
            cur["status"], cur["method"] = "curated", "hand-verified"
            frames.append(cur)
    if config.AUTO_METRICS_FILE.exists():
        auto = pd.read_csv(config.AUTO_METRICS_FILE, dtype={"period": str})
        frames.append(auto[auto.status.isin(["verified", "verified+xbrl"])])
    if not frames:
        return pd.DataFrame(columns=["company", "metric_id", "metric", "value", "unit", "period", "page",
                                     "quote", "note", "status", "basis", "period_end"])
    m = pd.concat(frames, ignore_index=True)
    meta = {r["company"]: r for r in REPORTS}
    m["basis"] = m["company"].map(lambda c: meta.get(c, {}).get("basis", "consolidated"))
    m["period_end"] = m["company"].map(lambda c: meta.get(c, {}).get("period_end", ""))
    m["period"] = m["period"].astype(str)
    m["rank"] = m["status"].map({"curated": 0, "verified+xbrl": 1, "verified": 2}).fillna(3)
    m = m.sort_values("rank").drop_duplicates(["company", "metric_id", "period"])
    m["metric"] = m["metric_id"].map(lambda i: METRIC_INFO.get(i, {}).get("name", i))
    return m.drop(columns="rank")


@st.cache_data
def page_count(corpus: str) -> int:
    return sum(1 for _ in open(config.PAGES_FILE)) if config.PAGES_FILE.exists() else 0


@st.cache_resource
def warm_retriever(corpus: str):
    try:
        return get_retriever()
    except FileNotFoundError:
        st.error(f"Search index missing for this corpus: run `RAG_CORPUS={corpus} python src/build_index.py`.")
        st.stop()


def esc(s) -> str:
    return html.escape(str(s))


def color(c, highlight=None):
    if highlight and c != highlight:
        return MUTED
    return COLORS.get(c, MUTED)


def dot(c):
    return f"<span class='dot' style='background:{color(c)}'></span>"


def fmt(v, unit):
    if pd.isna(v):
        return "–"
    if unit == "%":
        return f"{v:.1f}%"
    if "per share" in str(unit):
        return f"{v:,.2f}"
    return f"{v:,.1f}" if abs(v) < 1000 and v != int(v) else f"{v:,.0f}"


def unit_label(unit):
    return {"INR crore": "₹ crore", "USD million": "US$ million", "number": "", "INR per share": "₹ per share",
            "USD per share": "US$ per share"}.get(
        unit, unit)


# Money is compared in the corpus's target currency: crore for rupees, million otherwise.
_cur = config.CORPUS.get("target_currency", "INR")
TARGET = dict(target_currency=_cur, target_scale="crore" if _cur == "INR" else "million", fx=config.CORPUS.get("fx"))

TICK = {"curated": "✓ hand-verified", "verified+xbrl": "✓✓ quote + XBRL", "verified": "✓ quote on page"}

corpus = st.session_state.corpus
m = load_metrics(corpus)
latest = m.sort_values("period").groupby(["company", "metric_id"]).tail(1)

# --------------------------------------------------------------------- hero
sectors = sorted({config.SECTORS[c] for c in COMPANIES})
st.markdown(f"""
<div class="hero">
  <h1>Annual Report Analyst</h1>
  <p>{esc(config.CORPUS.get('name', corpus))} · {len(COMPANIES)} companies ·
     {esc(', '.join(PACKS[s].get('label', s) for s in sectors if s in PACKS))} · built by <b>Sadique</b></p>
  {''.join(f"<span class='chip'>{dot(c)}{esc(c)}</span>" for c in COMPANIES[:12])}
  {"<span class='chip'>+" + str(len(COMPANIES) - 12) + " more</span>" if len(COMPANIES) > 12 else ""}
  <div class="stat-row">
    <div><b>{page_count(corpus):,}</b>pages indexed</div>
    <div><b>{len(m):,}</b>values verified on their page</div>
    <div><b>Every answer</b>cited to a page, or refused</div>
  </div>
</div>
""", unsafe_allow_html=True)

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("### 📚 Corpus")
    pick_corpus = st.selectbox("Reports to analyse", CORPORA, index=CORPORA.index(corpus), key="corpus_pick",
                               help="Each corpus is a file in corpus/. Add your own with the 'Add a report' tab.")
    if pick_corpus != corpus:
        st.session_state.corpus = pick_corpus
        activate(pick_corpus)
        st.rerun()
    all_sectors = sorted({config.SECTORS[c] for c in COMPANIES})
    sec_pick = st.multiselect("Sectors", all_sectors, default=all_sectors,
                              format_func=lambda s: PACKS.get(s, {}).get("label", s))
    pool = [c for c in COMPANIES if config.SECTORS[c] in sec_pick]
    peers = st.multiselect("Peer group", pool, default=pool[:8],
                           help="Colours stay readable for up to 8 companies; beyond that use highlight.")
    highlight = st.selectbox("Highlight one company", ["(none)"] + peers)
    highlight = None if highlight == "(none)" else highlight
    if len(peers) > 8 and not highlight:
        st.info("More than 8 companies: pick one to highlight; the rest turn grey.")
    st.markdown("### ⚙️ Answer engine")
    choice = st.radio("LLM backend", llm.BACKENDS, index=llm.BACKENDS.index(llm.default_choice()),
                      format_func=lambda b: {"auto": "Auto (best available)", "claude": "Claude (cloud API)",
                                             "ollama": "Local LLM (Ollama)", "extractive": "No LLM (extractive)"}[b])
    backend = llm.resolve_backend(choice)
    icon = {"claude": "☁️", "ollama": "💻", "extractive": "📄"}.get(backend, "")
    st.markdown(f"<div class='engine'>{icon} <b>{esc(llm.describe(backend))}</b></div>", unsafe_allow_html=True)
    st.markdown("---")
    st.markdown("<div class='sub'><b>How every answer is checked</b><br>"
                "① scope rules<br>② the evidence must contain the key terms<br>"
                "③ every sentence must cite a page<br>④ every number must appear on that page<br>"
                "Anything that fails is removed or refused.</div>", unsafe_allow_html=True)

peers = peers or COMPANIES[:1]
mp = m[m.company.isin(peers)]
lp = latest[latest.company.isin(peers)]


# ------------------------------------------------------------------ helpers
def style_fig(fig, height):
    fig.update_layout(
        height=height, plot_bgcolor=SURFACE, paper_bgcolor=SURFACE, showlegend=False,
        font=dict(family=FONT, size=12, color=INK2), margin=dict(t=56, b=10, l=10, r=10),
        hoverlabel=dict(bgcolor="#fff", bordercolor="#e3e6eb", font=dict(color=INK, family=FONT)),
        bargap=0.45, uniformtext=dict(minsize=11, mode="show"))
    fig.update_yaxes(showgrid=True, gridcolor=GRID, gridwidth=1, zeroline=True, zerolinecolor="#d5d8de",
                     tickfont=dict(color=INK2), separatethousands=True)
    fig.update_xaxes(showgrid=False, tickfont=dict(color=INK, size=12))
    return fig


def bars(d, unit, width=0.36, value_col="value"):
    return go.Bar(
        x=d.company, y=d[value_col], width=width,
        marker=dict(color=[color(c, highlight) for c in d.company], cornerradius=4),
        text=[fmt(v, unit) for v in d[value_col]], textposition="outside", cliponaxis=False,
        textfont=dict(color=INK, size=12), customdata=d[["page", "quote"]].fillna("").values,
        hovertemplate="<b>%{x}</b>: %{text}<br>PDF page %{customdata[0]}<br>"
                      "<i>“%{customdata[1]}”</i><extra></extra>")


def render_answer(a, compact=False):
    if a.refused:
        why = a.text.replace("Not found in the reports.", "").strip() or \
            "The retrieved evidence doesn't support an answer, so the system refuses instead of guessing."
        st.markdown(f"<div class='refusal'>🚫 <b>Not found in the reports.</b>"
                    f"<div class='sub' style='margin:4px 0 0 0'>{esc(why)}</div></div>", unsafe_allow_html=True)
        return
    body = esc(a.text).replace("\n", "<br>")
    seen, cites = set(), []
    for c in a.citations:                      # one chip per page, even if two sentences cite it
        if (c["company"], c["page"]) not in seen:
            seen.add((c["company"], c["page"]))
            cites.append(c)
    chips = "".join(f"<span class='cite'>{dot(c['company'])}{esc(c['company'])} · p.{c['page']}"
                    + (f" <span style='color:{INK2}'>(printed {c['printed']})</span>" if c.get("printed") else "")
                    + "</span>" for c in cites)
    st.markdown(f"<div class='answer'>{body}<div>{chips}</div></div>", unsafe_allow_html=True)
    if not compact:
        with st.expander("Show the quoted evidence"):
            for c in a.citations:
                st.markdown(f"<div class='quote'><b>{esc(c['company'])} p.{c['page']}</b> · "
                            f"{esc(c['quote'][:300])}…</div>", unsafe_allow_html=True)
    if a.removed:
        st.warning("Removed because it had no citation or its number isn't on the cited page: "
                   + " | ".join(a.removed))


def warnings_card(unit, warns):
    # A note confirming an XBRL match is good news, not a caveat.
    items = "".join(f"<div class='sub'>{'✓' if 'matches XBRL' in w else '⚠️'} {esc(w)}</div>" for w in warns) or \
        "<div class='sub'>✓ Same unit, fiscal-year end and basis for every company shown.</div>"
    st.markdown(f"<div class='card'><div class='sub'><b>Unit</b><br>{esc(unit_label(unit) or 'count')}</div>"
                f"<div class='sub'><b>Before you compare</b></div>{items}</div>", unsafe_allow_html=True)


def shared_metrics(frame, need):
    counts = frame.groupby("metric_id").company.nunique()
    order = [mm["id"] for p in PACKS.values() for mm in p.get("metrics", [])]
    return [i for i in order if counts.get(i, 0) >= need]


tabs = st.tabs(["📈 Dashboard", "📊 Compare a metric", "📉 Trends", "💬 Ask the reports",
                "🆚 Compare companies", "🧾 Metrics & review", "➕ Add a report", "📚 Sources"])
tab_dash, tab_chart, tab_trend, tab_qa, tab_cmp, tab_rev, tab_add, tab_src = tabs

# ---------------------------------------------------------------- dashboard
with tab_dash:
    if lp.empty:
        st.info("No verified metrics yet for this peer group. Run `python src/extract_metrics.py` "
                "for this corpus, or add hand-verified rows to metrics.csv.")
    else:
        headline = ["revenue", "revenue_growth", "pat", "employees"]
        for row_start in range(0, len(peers), 4):
            cols = st.columns(4, gap="medium")
            for col, c in zip(cols, peers[row_start:row_start + 4]):
                sector_ids = [mm["id"] for mm in PACKS.get(config.SECTORS[c], {}).get("metrics", [])]
                ids = [i for i in headline + sector_ids if not lp[(lp.company == c) & (lp.metric_id == i)].empty][:5]
                items = ""
                for i in ids:
                    r = lp[(lp.company == c) & (lp.metric_id == i)].iloc[0]
                    lower = METRIC_INFO.get(i, {}).get("lower_is_better")
                    same = lp[lp.metric_id == i]
                    lead = len(same) > 1 and (same.value.idxmin() if lower else same.value.idxmax()) == r.name \
                        and r.unit == "%"
                    items += (f"<div class='kpi'><span class='lbl'>{esc(METRIC_INFO.get(i, {}).get('name', i))}"
                              f"{' 🏆' if lead else ''}</span><span><span class='val'>{fmt(r.value, r.unit)}</span>"
                              f"<span class='pg' title='{esc(TICK.get(r.status, ''))}'>p.{r.page}</span></span></div>")
                fy = next((rep["fy"] for rep in REPORTS if rep["company"] == c), "")
                with col:
                    st.markdown(f"<div class='card'><div class='co-head'><div class='bar' style='background:"
                                f"{color(c, highlight)}'></div><span>{esc(c)}</span></div>"
                                f"<div class='lead'>{esc(PACKS.get(config.SECTORS[c], {}).get('label', ''))} · "
                                f"{esc(fy)}</div>{items}</div>", unsafe_allow_html=True)
        st.markdown("<div class='lead'>Latest period each report discloses. 🏆 marks the leader among "
                    "percentage metrics (lowest where lower is better). The grey tag is the PDF page; hover it "
                    "for how the value was verified. Money values are in each report's own currency here; "
                    "the Compare tab converts them.</div>", unsafe_allow_html=True)

        ids = shared_metrics(lp, need=min(2, len(peers)))[:6]
        if ids and len(peers) <= 8:
            st.markdown("<div class='section'>Shared metrics side by side</div>"
                        "<div class='sub'>Hover a bar for the exact quote and the PDF page it came from.</div>",
                        unsafe_allow_html=True)
            fig = make_subplots(rows=1, cols=len(ids), horizontal_spacing=0.05,
                                subplot_titles=[METRIC_INFO.get(i, {}).get("name", i) for i in ids])
            for k, i in enumerate(ids, start=1):
                d, _ = comparable(lp[lp.metric_id == i], PACKS, **TARGET)
                d = d.dropna(subset=["value_norm"]).set_index("company")
                d = d.loc[[c for c in peers if c in d.index]].reset_index()
                if d.empty:
                    continue
                fig.add_trace(bars(d, d.unit_norm.iloc[0], value_col="value_norm"), row=1, col=k)
                fig.update_yaxes(range=[0, d.value_norm.max() * 1.22], row=1, col=k,
                                 tickformat="~s" if d.unit_norm.iloc[0] != "%" else None)
            style_fig(fig, 380)
            fig.update_annotations(font=dict(size=13, color=INK, family=FONT))
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

        rev = lp[lp.metric_id == "revenue"]
        emp = lp[lp.metric_id == "employees"]
        both = sorted(set(rev.company) & set(emp.company), key=peers.index)
        if both:
            st.markdown("<div class='section'>Derived: revenue per employee</div>"
                        f"<div class='sub'>Calculated by us from two reported figures (converted to {unit_label(TARGET['target_currency'] + ' ' + TARGET['target_scale'])}), "
                        "not stated in the reports. Year-end headcount, so treat it as indicative.</div>",
                        unsafe_allow_html=True)
            rr, _ = comparable(rev[rev.company.isin(both)], PACKS, **TARGET)
            rows_rpe = []
            # crore x 100 / people = lakh per person; million x 1000 / people = thousand per person
            inr = TARGET["target_currency"] == "INR"
            mult, big, small = (100, "cr", "lakh") if inr else (1000, "mn", "thousand")
            sym = "₹" if inr else TARGET["target_currency"] + " "
            for c in both:
                rv = rr[rr.company == c].iloc[0]
                ev = emp[emp.company == c].iloc[0]
                if pd.notna(rv.value_norm):
                    rows_rpe.append({"company": c, "value": round(rv.value_norm * mult / ev.value, 1),
                                     "page": f"{rv.page} & {ev.page}",
                                     "quote": f"{rv.value_norm:,.1f} {big} × {mult} ÷ {ev.value:,.0f} employees"})
            if rows_rpe:
                rpe = pd.DataFrame(rows_rpe).sort_values("value")
                c1, c2 = st.columns([3, 2], gap="large")
                with c1:
                    f2 = go.Figure(go.Bar(
                        y=rpe.company, x=rpe.value, orientation="h", width=0.34,
                        marker=dict(color=[color(c, highlight) for c in rpe.company], cornerradius=4),
                        text=[f"{sym}{v} {small}" for v in rpe.value], textposition="outside", cliponaxis=False,
                        textfont=dict(color=INK, size=12), customdata=rpe[["page", "quote"]].values,
                        hovertemplate="<b>%{y}</b>: %{text}<br>%{customdata[1]}<br>pages %{customdata[0]}"
                                      "<extra></extra>"))
                    style_fig(f2, 80 + 45 * len(rpe)).update_layout(margin=dict(t=6, b=6, l=10, r=70))
                    f2.update_xaxes(showgrid=True, gridcolor=GRID, range=[0, rpe.value.max() * 1.25])
                    f2.update_yaxes(showgrid=False, zeroline=False, tickfont=dict(color=INK, size=13))
                    st.plotly_chart(f2, width="stretch", config={"displayModeBar": False})
                with c2:
                    st.dataframe(rpe.rename(columns={"value": f"{sym.strip()} {small} / employee", "quote": "formula",
                                                     "page": "source pages"}), hide_index=True, width="stretch")

# -------------------------------------------------------- compare a metric
with tab_chart:
    ids = shared_metrics(lp, need=1)
    if not ids:
        st.info("No verified metrics for this peer group yet.")
    else:
        metric_id = st.selectbox("Metric", ids, format_func=lambda i: METRIC_INFO.get(i, {}).get("name", i))
        d, warns = comparable(lp[lp.metric_id == metric_id], PACKS, **TARGET)
        d = d.set_index("company").loc[[c for c in peers if c in set(d.company)]].reset_index()
        unit = d.unit_norm.dropna().iloc[0] if d.unit_norm.notna().any() else d.unit.iloc[0]
        fig = go.Figure(bars(d.dropna(subset=["value_norm"]), unit, width=0.22, value_col="value_norm"))
        style_fig(fig, 420).update_layout(margin=dict(t=30, b=10, l=10, r=10))
        fig.update_yaxes(range=[0, max(d.value_norm.max(), 0) * 1.2 or 1],
                         title=dict(text=f"{METRIC_INFO.get(metric_id, {}).get('name', metric_id)} "
                                         f"({unit_label(unit)})", font=dict(color=INK2)))
        dd = d.dropna(subset=["value_norm"])
        fig.update_xaxes(ticktext=[f"<b>{c}</b><br>PDF p.{p} · {year}" for c, p, year in
                                   zip(dd.company, dd.page, dd.period)], tickvals=list(dd.company))
        c1, c2 = st.columns([3, 2], gap="large")
        with c1:
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        with c2:
            warnings_card(unit, warns)
        st.markdown("<div class='section'>Traceability</div>", unsafe_allow_html=True)
        show = d.assign(fiscal_year_end=d.period_end.map(period_label))[
            ["company", "value", "unit", "value_norm", "unit_norm", "period", "fiscal_year_end", "basis", "page",
             "quote", "status", "note_norm"]].rename(columns={"value_norm": "compared value",
                                                               "unit_norm": "compared unit",
                                                               "note_norm": "conversion"})
        st.dataframe(show.fillna(""), hide_index=True, width="stretch")

# ------------------------------------------------------------------ trends
with tab_trend:
    multi = mp.groupby("metric_id").period.nunique()
    ids = [i for i in shared_metrics(mp, need=1) if multi.get(i, 0) >= 2]
    if not ids:
        st.info("Trends need at least two periods. They come from prior-year columns, multi-year tables, "
                "or several years of reports for the same company in the corpus.")
    else:
        metric_id = st.selectbox("Metric over time", ids, format_func=lambda i: METRIC_INFO.get(i, {}).get("name", i))
        d = mp[mp.metric_id == metric_id].sort_values("period")
        fig = go.Figure()
        for c in [c for c in peers if c in set(d.company)]:
            dc = d[d.company == c]
            if dc.unit.nunique() > 1:
                dc = dc[dc.unit == dc.unit.mode().iloc[0]]
            fig.add_trace(go.Scatter(
                x=dc.period.astype(int), y=dc.value, mode="lines+markers", name=c,
                line=dict(color=color(c, highlight), width=2), marker=dict(size=8),
                customdata=dc[["page", "quote"]].fillna("").values,
                hovertemplate=f"<b>{esc(c)}</b> %{{x}}: %{{y:,}}<br>PDF page %{{customdata[0]}}<extra></extra>"))
            last = dc.iloc[-1]
            fig.add_annotation(x=int(last.period), y=last.value, text=f" {esc(c)}", showarrow=False, xanchor="left",
                               font=dict(color=INK, size=12))
        style_fig(fig, 420).update_layout(showlegend=len(peers) > 4, margin=dict(t=20, b=10, l=10, r=90))
        # A numeric year axis keeps gaps honest: 2022 -> 2025 is three years wide.
        fig.update_xaxes(type="linear", dtick=1, tickformat="d", title="Fiscal year (ending)")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        st.markdown("<div class='lead'>Each point is a value verified on its page; hover for the page. Periods are "
                    "labelled by the year the fiscal year ends. Different companies may end their year in "
                    "different months.</div>", unsafe_allow_html=True)
        st.dataframe(d[["company", "period", "value", "unit", "page", "status"]], hide_index=True, width="stretch")

# -------------------------------------------------------------- R2 Q&A
with tab_qa:
    st.markdown("<div class='sub'>Ask anything about the reports in this corpus. Answers cite company and page, "
                "or say <b>Not found in the reports</b> instead of guessing.</div>", unsafe_allow_html=True)
    q = st.text_input("Your question", placeholder=f"e.g. What was {COMPANIES[0]}'s revenue for the year?")
    if q:
        with st.spinner("Searching the reports…"):
            warm_retriever(corpus)
            a = answer(q, backend=backend)
        who = "refusal gate (no LLM call)" if a.mode == "gate" else llm.describe(a.mode)
        st.markdown(f"<div class='lead'>Answered by {esc(who)}</div>", unsafe_allow_html=True)
        render_answer(a)
        with st.expander(f"Retrieved evidence · {len(a.sources)} pages · coverage {a.coverage:.2f}"):
            for s_ in a.sources:
                st.markdown(f"<div class='quote'><b>{esc(page_ref(s_))}</b> · {esc(s_['text'][:400])}…</div>",
                            unsafe_allow_html=True)

# ------------------------------------------------------- compare companies
with tab_cmp:
    st.markdown("<div class='sub'>The same question is asked separately for each company in the peer group, so "
                "each has its own evidence, citations and its own “not found”.</div>", unsafe_allow_html=True)
    cq = st.text_input("Question (don't name a company)", placeholder="e.g. What was the revenue for the year?",
                       key="cmp_q")
    if cq:
        with st.spinner("Asking each report…"):
            warm_retriever(corpus)
            res = compare(cq, backend=backend, companies=peers)
        items = list(res.items())
        for start in range(0, len(items), 3):
            for col, (c, a) in zip(st.columns(3, gap="medium"), items[start:start + 3]):
                with col:
                    st.markdown(f"<div class='co-head'><div class='bar' style='background:{color(c, highlight)}'>"
                                f"</div><span>{esc(c)}</span></div>", unsafe_allow_html=True)
                    render_answer(a, compact=True)

# --------------------------------------------------------- metrics & review
with tab_rev:
    st.markdown("<div class='sub'>Every value used in the charts, with how it was verified. Values are extracted "
                "automatically and accepted only if the quote is on the cited page and contains the value; "
                "hand-verified rows win.</div>", unsafe_allow_html=True)
    st.dataframe(mp[["company", "metric", "period", "value", "unit", "page", "status", "method", "quote"]]
                 .sort_values(["company", "metric", "period"]), hide_index=True, width="stretch")
    if config.REVIEW_FILE.exists():
        rv = pd.read_csv(config.REVIEW_FILE)
        rv = rv[rv.company.isin(peers)]
        st.markdown(f"<div class='section'>Review list · {len(rv)} candidates</div>"
                    "<div class='sub'>Candidates that failed verification. Check the page; if one is right, "
                    "copy it into metrics.csv with its exact quote.</div>", unsafe_allow_html=True)
        st.dataframe(rv[["company", "metric", "period", "value", "unit", "page", "reason", "quote"]],
                     hide_index=True, width="stretch")
    if st.button("Re-run extraction for this corpus"):
        with st.status("Extracting metrics…", expanded=True) as stt:
            env = {**os.environ, "RAG_CORPUS": corpus}
            out = subprocess.run([sys.executable, "src/extract_metrics.py", "--backend", backend], cwd=ROOT,
                                 env=env, capture_output=True, text=True)
            st.code(out.stderr[-1500:] or out.stdout[-1500:])
            stt.update(label="Done", state="complete")
        st.cache_data.clear()
        st.rerun()

# ------------------------------------------------------------ add a report
with tab_add:
    st.markdown("<div class='sub'>Upload an annual report PDF. It is added to the <b>my_reports</b> corpus "
                "(corpus/my_reports.yaml), then extracted, indexed and its metrics pulled out with proof. "
                "A few hundred pages take one to three minutes.</div>", unsafe_allow_html=True)
    with st.form("add"):
        up = st.file_uploader("Annual report (PDF)", type=["pdf"])
        c1, c2, c3 = st.columns(3)
        company = c1.text_input("Company short name", placeholder="e.g. Wipro")
        aliases = c1.text_input("Other names (comma-separated)", placeholder="e.g. wipro limited")
        pack_ids = sorted(p.stem for p in config.PACKS_DIR.glob("*.yaml") if p.stem != "common")
        own = config.SECTORS.get(COMPANIES[0]) if COMPANIES else None
        sector = c2.selectbox("Sector", pack_ids, index=pack_ids.index(own) if own in pack_ids else 0,
                              format_func=lambda s: yaml.safe_load(open(config.PACKS_DIR / f"{s}.yaml")).get("label", s))
        fy = c2.text_input("Fiscal year label", value="FY2025-26")
        period_end = c3.text_input("Fiscal year ends on", value="2026-03-31")
        basis = c3.selectbox("Figures", ["consolidated", "standalone"])
        currency = c3.selectbox("Reporting currency", ["INR", "USD"])
        go_btn = st.form_submit_button("Add and analyse")
    if go_btn:
        if not up or not company.strip():
            st.error("Choose a PDF and give the company a name.")
        else:
            cfile = ROOT / "corpus/my_reports.yaml"
            spec = yaml.safe_load(cfile.read_text()) if cfile.exists() else {
                "name": "My reports", "data_dir": "data/corpora/my_reports",
                "reports_dir": "data/corpora/my_reports/reports", "target_currency": "INR", "fx": {}, "reports": []}
            rdir = ROOT / spec["reports_dir"]
            rdir.mkdir(parents=True, exist_ok=True)
            fname = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in up.name)
            (rdir / fname).write_bytes(up.getvalue())
            spec["reports"] = [r for r in spec["reports"] if r["file"] != fname] + [{
                "company": company.strip(), "aliases": [a.strip().lower() for a in aliases.split(",") if a.strip()],
                "sector": sector, "fiscal_year": fy, "period_end": period_end, "basis": basis,
                "currency": currency, "file": fname, "title": f"{company.strip()} Annual Report {fy}"}]
            cfile.write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True))
            env = {**os.environ, "RAG_CORPUS": "my_reports"}
            ok = True
            with st.status("Analysing the report…", expanded=True) as stt:
                for label, step in [("Reading pages (OCR where needed)", ["src/ingest.py"]),
                                    ("Building the search index", ["src/build_index.py"]),
                                    ("Extracting metrics with proof", ["src/extract_metrics.py", "--backend", backend])]:
                    st.write(label + "…")
                    out = subprocess.run([sys.executable, *step], cwd=ROOT, env=env, capture_output=True, text=True)
                    st.code((out.stderr or out.stdout)[-800:])
                    if out.returncode != 0:
                        ok = False
                        stt.update(label=f"Failed at: {label}", state="error")
                        break
                if ok:
                    stt.update(label="Done. Switched to the my_reports corpus.", state="complete")
            if ok:
                st.session_state.corpus = "my_reports"
                activate("my_reports")
                st.rerun()

# ----------------------------------------------------------------- sources
with tab_src:
    st.markdown(f"<div class='sub'>Corpus file: <code>{esc(config.CORPUS_FILE.relative_to(ROOT))}</code>. "
                "Page numbers are PDF page numbers (what your viewer shows); the printed page number is shown "
                "too where it can be detected reliably.</div>", unsafe_allow_html=True)
    st.dataframe(pd.DataFrame(REPORTS)[["company", "sector", "title", "fy", "period_end", "basis", "currency", "file"]],
                 hide_index=True, width="stretch")
    fx = config.CORPUS.get("fx") or {}
    if fx:
        st.markdown("<div class='sub'><b>Exchange rates used for comparisons</b></div>", unsafe_allow_html=True)
        st.dataframe(pd.DataFrame([{"pair": k, **v} for k, v in fx.items()]), hide_index=True)
