"""Streamlit front-end.

Tabs
  Dashboard         - KPI cards, small-multiple bar charts, derived metric    [bonus]
  Compare a metric  - one metric, full traceability table                      [R1]
  Ask the reports   - grounded Q&A with citations / refusals                   [R2]
  Compare all three - same question answered per company, side by side         [bonus]
  Sources           - source register

Design notes (from the data-viz method we followed):
  - One fixed colour per company, validated for colour-blind separation
    (blue / orange / aqua, OKLab ΔE >= 12.6 for every pair).  Colours follow the
    company everywhere and never carry text: values and labels use text inks.
  - Thin bars with 4px rounded ends, a hairline recessive grid, a value label
    on each bar end, and a table view behind every chart.
  - Every number on screen shows the PDF page it came from.

Run:  streamlit run app.py
Author: Sadique
"""
import html
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).parent / "src"))
import llm  # noqa: E402
from answer import answer, compare, page_ref  # noqa: E402
from config import COMPANIES, REPORTS  # noqa: E402
from retrieve import get_retriever  # noqa: E402

COLORS = {"TCS": "#257de0", "Infosys": "#f47230", "HCLTech": "#00b894"}
INK, INK2, GRID, SURFACE = "#191919", "#666666", "#ececec", "#ffffff"
FONT = "Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"

st.set_page_config(page_title="IT Annual Report Analyst", page_icon="📊", layout="wide")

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


@st.cache_data
def load_metrics():
    return pd.read_csv(Path(__file__).parent / "data/metrics.csv")


@st.cache_resource
def warm_retriever():
    try:
        return get_retriever()
    except FileNotFoundError:
        st.error("Search index missing: run `python src/build_index.py` in Terminal, then refresh.")
        st.stop()


def esc(s) -> str:
    return html.escape(str(s))


def dot(company):
    return f"<span class='dot' style='background:{COLORS[company]}'></span>"


def fmt(v, unit):
    return f"{v:.1f}%" if unit == "%" else f"{v:,.0f}"


m = load_metrics()
pick = lambda c, met: m[(m.company == c) & (m.metric == met)].iloc[0]  # noqa: E731

# --------------------------------------------------------------------- hero
st.markdown(f"""
<div class="hero">
  <h1>IT Annual Report Analyst</h1>
  <p>TCS vs Infosys vs HCLTech · FY2025-26 integrated annual reports · built by <b>Sadique</b></p>
  {''.join(f"<span class='chip'>{dot(c)}{c}</span>" for c in COMPANIES)}
  <div class="stat-row">
    <div><b>1,230</b>pages indexed</div>
    <div><b>15 / 15</b>chart values verified on their page</div>
    <div><b>Every answer</b>cited to a page, or refused</div>
  </div>
</div>
""", unsafe_allow_html=True)

if not (Path(__file__).parent / "data/index/bm25.pkl").exists():
    st.error("The search index hasn't been built yet. In Terminal, run `python src/build_index.py`, "
             "then refresh. The charts still work.")

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("### ⚙️ Answer engine")
    choice = st.radio("LLM backend", llm.BACKENDS, index=llm.BACKENDS.index(llm.default_choice()),
                      format_func=lambda b: {"auto": "Auto (best available)",
                                             "claude": "Claude (cloud API)",
                                             "ollama": "Local LLM (Ollama)",
                                             "extractive": "No LLM (extractive)"}[b])
    backend = llm.resolve_backend(choice)
    icon = {"claude": "☁️", "ollama": "💻", "extractive": "📄"}.get(backend, "")
    st.markdown(f"<div class='engine'>{icon} <b>{esc(llm.describe(backend))}</b></div>",
                unsafe_allow_html=True)
    if backend == "ollama" and not llm.ollama_available():
        st.warning(f"Ollama isn't running or `{llm.OLLAMA_MODEL}` isn't pulled. "
                   f"Run `ollama pull {llm.OLLAMA_MODEL}`. Falling back to extractive.")
    if backend == "claude" and not llm.claude_available():
        st.warning("No Claude credentials found. Run `ant auth login` or set ANTHROPIC_API_KEY. "
                   "Until then answers fall back to extractive mode.")
    st.markdown("---")
    st.markdown("<div class='sub'><b>How every answer is checked</b><br>"
                "① scope rules<br>② the evidence must contain the key terms<br>"
                "③ every sentence must cite a page<br>④ every number must appear on that page<br>"
                "Anything that fails is removed or refused.</div>", unsafe_allow_html=True)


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


def bars(d, unit):
    return go.Bar(
        x=d.company, y=d.value, width=0.36,
        marker=dict(color=[COLORS[c] for c in d.company], cornerradius=4),
        text=[fmt(v, unit) for v in d.value], textposition="outside", cliponaxis=False,
        textfont=dict(color=INK, size=12),
        customdata=d[["page", "quote"]].values,
        hovertemplate="<b>%{x}</b>: %{text}<br>PDF page %{customdata[0]}<br>"
                      "<i>“%{customdata[1]}”</i><extra></extra>")


def render_answer(a, compact=False):
    if a.refused:
        why = a.text.replace("Not found in the reports.", "").strip() or \
            "The retrieved evidence doesn't support an answer, so the system refuses instead of guessing."
        st.markdown(f"<div class='refusal'>🚫 <b>Not found in the reports.</b>"
                    f"<div class='sub' style='margin:4px 0 0 0'>{esc(why)}</div></div>",
                    unsafe_allow_html=True)
        return
    body = esc(a.text).replace("\n", "<br>")
    seen, cites = set(), []
    for c in a.citations:                      # one chip per page, even if two sentences cite it
        if (c["company"], c["page"]) not in seen:
            seen.add((c["company"], c["page"])); cites.append(c)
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


tab_dash, tab_chart, tab_qa, tab_cmp, tab_src = st.tabs(
    ["📈 Dashboard", "📊 Compare a metric", "💬 Ask the reports", "🆚 Compare all three", "📚 Sources"])

# ---------------------------------------------------------------- dashboard
with tab_dash:
    LOWER_IS_BETTER = {"Voluntary attrition (IT services)"}
    leader = {}
    for met in m.metric.unique():
        d = m[m.metric == met]
        leader[met] = d.loc[(d.value.idxmin() if met in LOWER_IS_BETTER else d.value.idxmax()), "company"]

    rows = [("Revenue", "Revenue from operations (consolidated)", "Revenue growth (reported currency)"),
            ("Operating margin", "Operating margin", None),
            ("Employees", "Employees (year end)", None),
            ("Voluntary attrition", "Voluntary attrition (IT services)", None)]
    for col, c in zip(st.columns(3, gap="medium"), COMPANIES):
        items = ""
        for label, met, growth in rows:
            r = pick(c, met)
            v = ("₹" if met.startswith("Revenue") else "") + fmt(r.value, r.unit)
            extra = f"<span class='delta'>▲ {pick(c, growth).value:.1f}%</span>" if growth else ""
            star = " 🏆" if leader[met] == c else ""
            items += (f"<div class='kpi'><span class='lbl'>{label}{star}</span>"
                      f"<span><span class='val'>{v}</span>{extra}<span class='pg'>p.{r.page}</span></span></div>")
        with col:
            st.markdown(f"<div class='card'><div class='co-head'><div class='bar' style='background:{COLORS[c]}'>"
                        f"</div><span>{c}</span></div>{items}</div>", unsafe_allow_html=True)
    st.markdown("<div class='lead'>🏆 marks the leader on each metric (lowest for attrition). Revenue in ₹ crore; "
                "▲ is year-on-year growth in reported currency; the grey tag is the PDF page.</div>",
                unsafe_allow_html=True)

    st.markdown("<div class='section'>All metrics side by side</div>"
                "<div class='sub'>Hover a bar for the exact quote and the PDF page it came from.</div>",
                unsafe_allow_html=True)
    metrics = m.metric.unique().tolist()
    short = {"Revenue from operations (consolidated)": "Revenue (₹ crore)",
             "Revenue growth (reported currency)": "Revenue growth (%)",
             "Operating margin": "Operating margin (%)", "Employees (year end)": "Employees",
             "Voluntary attrition (IT services)": "Voluntary attrition (%)"}
    fig = make_subplots(rows=1, cols=len(metrics), subplot_titles=[short.get(x, x) for x in metrics],
                        horizontal_spacing=0.05)
    for i, met in enumerate(metrics, start=1):
        d = m[m.metric == met]
        fig.add_trace(bars(d, d.unit.iloc[0]), row=1, col=i)
        fig.update_yaxes(range=[0, d.value.max() * 1.22], row=1, col=i,
                         tickformat="~s" if d.unit.iloc[0] != "%" else None)
    style_fig(fig, 400)
    fig.update_annotations(font=dict(size=13, color=INK, family=FONT))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    st.markdown("<div class='section'>Derived: revenue per employee</div>"
                "<div class='sub'>Calculated by us from two reported figures, not stated in the reports. "
                "Uses year-end headcount, so treat it as indicative.</div>", unsafe_allow_html=True)
    rows_rpe = []
    for c in COMPANIES:
        rev, emp = pick(c, "Revenue from operations (consolidated)"), pick(c, "Employees (year end)")
        rows_rpe.append({"company": c, "value": round(rev.value * 100 / emp.value, 1),
                         "page": f"{rev.page} & {emp.page}",
                         "quote": f"{rev.value:,.0f} cr × 100 ÷ {emp.value:,.0f} employees"})
    rpe = pd.DataFrame(rows_rpe).sort_values("value")
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        f2 = go.Figure(go.Bar(
            y=rpe.company, x=rpe.value, orientation="h", width=0.34,
            marker=dict(color=[COLORS[c] for c in rpe.company], cornerradius=4),
            text=[f"₹{v} lakh" for v in rpe.value], textposition="outside", cliponaxis=False,
            textfont=dict(color=INK, size=12), customdata=rpe[["page", "quote"]].values,
            hovertemplate="<b>%{y}</b>: %{text}<br>%{customdata[1]}<br>pages %{customdata[0]}<extra></extra>"))
        style_fig(f2, 220).update_layout(margin=dict(t=6, b=6, l=10, r=70), bargap=0.5)
        f2.update_xaxes(showgrid=True, gridcolor=GRID, range=[0, rpe.value.max() * 1.25])
        f2.update_yaxes(showgrid=False, zeroline=False, tickfont=dict(color=INK, size=13))
        st.plotly_chart(f2, width="stretch", config={"displayModeBar": False})
    with c2:
        st.dataframe(rpe.rename(columns={"value": "₹ lakh / employee", "quote": "formula",
                                         "page": "source pages"})[["company", "₹ lakh / employee", "formula",
                                                                   "source pages"]],
                     hide_index=True, width="stretch")

# -------------------------------------------------------- R1 single metric
with tab_chart:
    metric = st.selectbox("Metric", m["metric"].unique().tolist())
    d = m[m["metric"] == metric].copy()
    unit = d["unit"].iloc[0]
    fig = go.Figure(bars(d, unit)).update_traces(width=0.22)
    style_fig(fig, 420).update_layout(margin=dict(t=30, b=10, l=10, r=10))
    fig.update_yaxes(range=[0, d.value.max() * 1.2],
                     title=dict(text=f"{metric} ({unit})", font=dict(color=INK2)))
    fig.update_xaxes(ticktext=[f"<b>{c}</b><br>PDF p.{p}" for c, p in zip(d.company, d.page)],
                     tickvals=list(d.company))
    c1, c2 = st.columns([3, 2], gap="large")
    with c1:
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with c2:
        notes = "".join(f"<div class='sub'>{dot(r.company)} <b>{esc(r.company)}</b>: {esc(r.note)}</div>"
                        for r in d.itertuples() if isinstance(r.note, str))
        st.markdown(f"<div class='card'><div class='sub'><b>Unit</b><br>{esc(unit)}</div>"
                    "<div class='sub'><b>Fiscal year</b><br>FY2025-26 (Apr 2025 to Mar 2026), consolidated, "
                    "Ind AS for all three, so the bars are like-for-like unless a note says otherwise.</div>"
                    + (f"<div class='sub'><b>⚠️ Definition differences</b></div>{notes}" if notes else "")
                    + "</div>", unsafe_allow_html=True)
    st.markdown("<div class='section'>Traceability</div>", unsafe_allow_html=True)
    st.dataframe(d[["company", "value", "unit", "fiscal_year", "page", "quote", "note"]].fillna(""),
                 hide_index=True, width="stretch")

# -------------------------------------------------------------- R2 Q&A
with tab_qa:
    st.markdown("<div class='sub'>Ask anything about the three reports. Answers cite company and page, "
                "or say <b>Not found in the reports</b> instead of guessing.</div>", unsafe_allow_html=True)
    examples = ["What was TCS's voluntary attrition in FY 2026?",
                "How many employees does HCLTech have?",
                "What was Infosys's consolidated revenue and growth in fiscal 2026?",
                "What is TCS's share price target for 2027?",
                "How many employees does Wipro have?"]
    ex = st.selectbox("Try an example", [""] + examples)
    q = st.text_input("Your question", value=ex, placeholder="e.g. Who is the CEO of Infosys?")
    if q:
        with st.spinner("Searching 1,230 pages…"):
            warm_retriever()
            a = answer(q, backend=backend)
        who = "refusal gate (no LLM call)" if a.mode == "gate" else llm.describe(a.mode)
        st.markdown(f"<div class='lead'>Answered by {esc(who)}</div>", unsafe_allow_html=True)
        render_answer(a)
        with st.expander(f"Retrieved evidence · {len(a.sources)} pages · coverage {a.coverage:.2f}"):
            for s in a.sources:
                st.markdown(f"<div class='quote'><b>{esc(page_ref(s))}</b> · {esc(s['text'][:400])}…</div>",
                            unsafe_allow_html=True)

# ----------------------------------------------------- compare all three
with tab_cmp:
    st.markdown("<div class='sub'>The same question is asked separately for each company, so each column "
                "has its own evidence, citations and its own “not found”.</div>", unsafe_allow_html=True)
    topics = ["What was the voluntary attrition rate in FY 2026?",
              "What was the consolidated revenue and growth in fiscal 2026?",
              "What was the operating margin in fiscal 2026?",
              "How many employees did the company have at the end of the year?",
              "What are the key investments and initiatives in generative AI?",
              "What are the main risks identified by the company?",
              "What dividend per share was declared for the year?"]
    t = st.selectbox("Pick a topic", [""] + topics, key="cmp_pick")
    cq = st.text_input("…or write your own (don't name a company)", value=t, key="cmp_q")
    if cq:
        with st.spinner("Asking each report…"):
            warm_retriever()
            res = compare(cq, backend=backend)
        for col, (c, a) in zip(st.columns(3, gap="medium"), res.items()):
            with col:
                st.markdown(f"<div class='co-head'><div class='bar' style='background:{COLORS[c]}'></div>"
                            f"<span>{c}</span></div>", unsafe_allow_html=True)
                render_answer(a, compact=True)

# ----------------------------------------------------------------- sources
with tab_src:
    st.markdown("<div class='sub'>Page numbers are PDF page numbers (what your viewer shows). Where it can be "
                "detected reliably, the printed page number is shown too.</div>", unsafe_allow_html=True)
    st.dataframe(pd.DataFrame(REPORTS)[["company", "title", "fy", "file"]], hide_index=True, width="stretch")
