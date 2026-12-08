"""Streamlit front-end.

Tabs
  Dashboard        - all metrics at once (small multiples) + derived metric   [bonus]
  Compare a metric - one metric, full traceability table                      [R1]
  Ask the reports  - grounded Q&A with citations / refusals                   [R2]
  Compare all three- same question answered per company, side by side         [bonus]
  Sources          - source register

Run:  streamlit run app.py
Author: Sadique
"""
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).parent / "src"))
import llm  # noqa: E402
from answer import answer, compare, page_ref  # noqa: E402
from config import COMPANIES, REPORTS  # noqa: E402
from retrieve import get_retriever  # noqa: E402

COLORS = {"TCS": "#2a6fdb", "Infosys": "#16a085", "HCLTech": "#8e44ad"}

st.set_page_config(page_title="IT Annual Report Analyst", layout="wide")
st.title("IT Annual Report Analyst: TCS vs Infosys vs HCLTech")
st.caption("Built by Sadique. Every number and answer comes only from the three FY2025-26 "
           "annual reports and carries its company, report and PDF page.")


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


m = load_metrics()

if not (Path(__file__).parent / "data/index/bm25.pkl").exists():
    st.error("The search index hasn't been built yet. In Terminal, run:\n\n"
             "`python src/build_index.py`\n\nthen refresh this page. The charts below still work.")

# ----------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Answer engine")
    choice = st.radio("LLM backend", llm.BACKENDS, index=llm.BACKENDS.index(llm.default_choice()),
                      format_func=lambda b: {"auto": "Auto (best available)",
                                             "claude": "Claude (cloud API)",
                                             "ollama": "Local LLM (Ollama)",
                                             "extractive": "No LLM (extractive)"}[b])
    backend = llm.resolve_backend(choice)
    st.markdown(f"Using: **{llm.describe(backend)}**")
    if backend == "ollama" and not llm.ollama_available():
        st.warning(f"Ollama is not running or `{llm.OLLAMA_MODEL}` is not pulled. "
                   f"Run `ollama pull {llm.OLLAMA_MODEL}`. Falling back to extractive.")
    if backend == "claude" and not llm.claude_available():
        st.warning("No Claude credentials found. Run `ant auth login` or set ANTHROPIC_API_KEY. "
                   "Until then answers fall back to extractive mode.")


def show_answer(a, compact=False):
    if a.refused:
        st.error(a.text)
        return
    st.success(a.text)
    for c in a.citations:
        pr = f" (printed page {c['printed']})" if c.get("printed") else ""
        line = f"**{c['company']}**, *{c['title']}*, PDF page **{c['page']}**{pr}"
        st.markdown(f"- {line}" if compact else f"- {line}  \n  > {c['quote'][:250]}…")
    if a.removed:
        st.warning("Removed because a number in it does not appear on the cited page: "
                   + " | ".join(a.removed))


tab_dash, tab_chart, tab_qa, tab_cmp, tab_src = st.tabs(
    ["📈 Dashboard", "📊 Compare a metric", "💬 Ask the reports", "🆚 Compare all three", "📚 Sources"])

# --------------------------------------------------------------- dashboard
with tab_dash:
    cols = st.columns(3)
    pick = lambda c, met: m[(m.company == c) & (m.metric == met)].iloc[0]  # noqa: E731
    for col, c in zip(cols, COMPANIES):
        with col:
            st.markdown(f"### <span style='color:{COLORS[c]}'>{c}</span>", unsafe_allow_html=True)
            rev, gr = pick(c, "Revenue from operations (consolidated)"), pick(c, "Revenue growth (reported currency)")
            st.metric("Revenue (₹ crore)", f"{rev.value:,.0f}", f"{gr.value:+.1f}% YoY",
                      help=f"Revenue p.{rev.page}, growth p.{gr.page}")
            om, emp, att = (pick(c, "Operating margin"), pick(c, "Employees (year end)"),
                            pick(c, "Voluntary attrition (IT services)"))
            st.metric("Operating margin", f"{om.value:.1f}%", help=f"p.{om.page}. {om.note if isinstance(om.note, str) else ''}")
            st.metric("Employees", f"{emp.value:,.0f}", help=f"p.{emp.page}")
            st.metric("Voluntary attrition", f"{att.value:.1f}%", help=f"p.{att.page}")

    metrics = m.metric.unique().tolist()
    fig = make_subplots(rows=1, cols=len(metrics), subplot_titles=[
        f"{x}<br><sub>{m[m.metric == x].unit.iloc[0]}</sub>" for x in metrics])
    for i, met in enumerate(metrics, start=1):
        d = m[m.metric == met]
        fig.add_trace(go.Bar(
            x=d.company, y=d.value, marker_color=[COLORS[c] for c in d.company],
            text=[f"{v:,.1f}" if u == "%" else f"{v/1000:,.0f}k" for v, u in zip(d.value, d.unit)],
            textposition="outside", cliponaxis=False,
            customdata=d[["page", "quote"]].values,
            hovertemplate="%{x}: %{y:,}<br>source p.%{customdata[0]}<br>%{customdata[1]}<extra></extra>",
            showlegend=False), row=1, col=i)
        fig.update_xaxes(ticktext=[f"{c}<br>p.{p}" for c, p in zip(d.company, d.page)],
                         tickvals=list(d.company), row=1, col=i)
    fig.update_layout(height=430, margin=dict(t=90, b=40), font=dict(size=11))
    fig.update_annotations(font_size=12)
    st.plotly_chart(fig, width="stretch")
    st.caption("The page under each bar is the PDF page where the value appears. Hover for the exact quote.")

    st.subheader("Derived: revenue per employee")
    rows = []
    for c in COMPANIES:
        rev, emp = pick(c, "Revenue from operations (consolidated)"), pick(c, "Employees (year end)")
        rows.append({"company": c, "₹ lakh per employee": round(rev.value * 100 / emp.value, 1),
                     "formula": f"{rev.value:,.0f} cr × 100 / {emp.value:,.0f}",
                     "sources": f"revenue p.{rev.page}, employees p.{emp.page}"})
    rpe = pd.DataFrame(rows)
    st.plotly_chart(px.bar(rpe, x="company", y="₹ lakh per employee", color="company", text="₹ lakh per employee",
                           color_discrete_map=COLORS, height=320).update_layout(showlegend=False),
                    width="stretch")
    st.dataframe(rpe, hide_index=True, width="stretch")
    st.info("Derived metric: computed by us from two reported figures, not stated in the reports. "
            "Year-end headcount is used, not the average, so treat this as indicative.")

# ---------------------------------------------------------- R1 single metric
with tab_chart:
    metric = st.selectbox("Metric", m["metric"].unique().tolist())
    d = m[m["metric"] == metric].copy()
    unit = d["unit"].iloc[0]
    d["label"] = d.apply(lambda r: f"{r['value']:,.1f}" if unit == "%" else f"{r['value']:,.0f}", axis=1)
    fig = px.bar(d, x="company", y="value", text="label", color="company", color_discrete_map=COLORS,
                 hover_data={"page": True, "quote": True, "note": True, "fiscal_year": True},
                 labels={"value": f"{metric} ({unit})", "company": ""})
    for _, r in d.iterrows():
        fig.add_annotation(x=r["company"], y=0, text=f"source: {r['company']} AR p.{r['page']}",
                           showarrow=False, yshift=-38, font=dict(size=11, color="gray"))
    fig.update_layout(showlegend=False, height=430, margin=dict(b=80))
    st.plotly_chart(fig, width="stretch")
    st.markdown(f"**Unit:** {unit} · **Fiscal year:** all three are FY2025-26 (April 2025 to "
                "March 2026), consolidated, Ind AS, so the bars are like-for-like unless a note says otherwise.")
    st.dataframe(d[["company", "value", "unit", "fiscal_year", "page", "quote", "note"]],
                 hide_index=True, width="stretch")
    notes = d["note"].dropna()
    if len(notes):
        st.warning("Definition differences: " + " | ".join(
            f"{c}: {n}" for c, n in zip(d.loc[notes.index, "company"], notes)))

# ------------------------------------------------------------------- R2 Q&A
with tab_qa:
    st.caption("Questions not answerable from the reports return 'Not found in the reports.'")
    examples = ["What was TCS's voluntary attrition in FY 2026?",
                "How many employees does HCLTech have?",
                "What was Infosys's consolidated revenue and growth in fiscal 2026?",
                "What is TCS's share price target for 2027?",
                "How many employees does Wipro have?"]
    ex = st.selectbox("Try an example", [""] + examples)
    q = st.text_input("Your question", value=ex)
    if q:
        with st.spinner("Searching the reports..."):
            warm_retriever()
            a = answer(q, backend=backend)
        st.caption(f"Answered by: {llm.describe(a.mode) if a.mode != 'gate' else 'refusal gate (no LLM call)'}")
        show_answer(a)
        with st.expander(f"Retrieved evidence (coverage score {a.coverage:.2f})"):
            for s in a.sources:
                st.markdown(f"**{page_ref(s)}** · {s['text'][:400]}…")

# ---------------------------------------------------------- compare all three
with tab_cmp:
    st.caption("Asks the same question separately for each company: each column gets its own "
               "evidence, its own citations, and its own 'not found'.")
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
        with st.spinner("Asking each report..."):
            warm_retriever()
            res = compare(cq, backend=backend)
        for col, (c, a) in zip(st.columns(3), res.items()):
            with col:
                st.markdown(f"#### <span style='color:{COLORS[c]}'>{c}</span>", unsafe_allow_html=True)
                show_answer(a, compact=True)

# ---------------------------------------------------------------- sources
with tab_src:
    st.table(pd.DataFrame(REPORTS)[["company", "title", "fy", "file"]])
    st.caption("Page numbers are PDF page numbers (the number your PDF viewer shows), "
               "which can differ from the page numbers printed on the report.")
