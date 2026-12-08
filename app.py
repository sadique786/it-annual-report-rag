"""Streamlit front-end: R1 (comparison chart) + R2 (grounded Q&A).

Run:  streamlit run app.py
Author: Sadique
"""
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "src"))
from answer import answer, _has_llm  # noqa: E402
from config import REPORTS  # noqa: E402
from retrieve import get_retriever  # noqa: E402

st.set_page_config(page_title="IT Annual Report Analyst", layout="wide")
st.title("IT Annual Report Analyst: TCS vs Infosys vs HCLTech")
st.caption("Built by Sadique. Every number and answer comes only from the three FY2025-26 "
           "annual reports and carries its company, report and PDF page.")

tab_chart, tab_qa, tab_sources = st.tabs(["📊 Compare", "💬 Ask the reports", "📚 Sources"])

# ------------------------------------------------------------------- R1 chart
with tab_chart:
    m = pd.read_csv(Path(__file__).parent / "data/metrics.csv")
    metric = st.selectbox("Metric", m["metric"].unique().tolist())
    d = m[m["metric"] == metric].copy()
    unit = d["unit"].iloc[0]
    d["label"] = d.apply(lambda r: f"{r['value']:,.1f}" if unit == "%" else f"{r['value']:,.0f}", axis=1)
    d["source"] = d.apply(lambda r: f"p.{r['page']}", axis=1)
    fig = px.bar(d, x="company", y="value", text="label", color="company",
                 color_discrete_map={"TCS": "#2a6fdb", "Infosys": "#16a085", "HCLTech": "#8e44ad"},
                 hover_data={"page": True, "quote": True, "note": True, "fiscal_year": True},
                 labels={"value": f"{metric} ({unit})", "company": ""})
    fig.update_layout(showlegend=False, height=430)
    for _, r in d.iterrows():
        fig.add_annotation(x=r["company"], y=0, text=f"source: {r['company']} AR p.{r['page']}",
                           showarrow=False, yshift=-38, font=dict(size=11, color="gray"))
    fig.update_layout(margin=dict(b=80))
    st.plotly_chart(fig, width="stretch")
    st.markdown(f"**Unit:** {unit} · **Fiscal year:** all three are FY2025-26 (April 2025 to "
                "March 2026), consolidated, Ind AS, so the bars are like-for-like unless a note says otherwise.")
    st.dataframe(d[["company", "value", "unit", "fiscal_year", "page", "quote", "note"]],
                 hide_index=True, width="stretch")
    notes = d["note"].dropna()
    if len(notes):
        st.warning("Definition differences: " + " | ".join(f"{c}: {n}" for c, n in zip(d.loc[notes.index, 'company'], notes)))

# ------------------------------------------------------------------- R2 Q&A
with tab_qa:
    mode = "Claude (grounded generation)" if _has_llm() else "Extractive (no API key set)"
    st.caption(f"Answer mode: **{mode}**. Questions not answerable from the reports return "
               "'Not found in the reports.'")
    examples = ["What was TCS's voluntary attrition in FY 2026?",
                "How many employees does HCLTech have?",
                "What was Infosys's consolidated revenue and growth in fiscal 2026?",
                "What is TCS's share price target for 2027?",
                "How many employees does Wipro have?"]
    pick = st.selectbox("Try an example", [""] + examples)
    q = st.text_input("Your question", value=pick)
    if q:
        with st.spinner("Searching the reports..."):
            get_retriever()
            a = answer(q)
        if a.refused:
            st.error(a.text)
        else:
            st.success(a.text)
            st.markdown("**Citations**")
            for c in a.citations:
                st.markdown(f"- **{c['company']}**, *{c['title']}*, page **{c['page']}**  \n"
                            f"  > {c['quote'][:250]}…")
        with st.expander(f"Retrieved evidence (coverage score {a.coverage:.2f})"):
            for s in a.sources:
                st.markdown(f"**{s['company']} p.{s['page']}** · {s['text'][:400]}…")

# ---------------------------------------------------------------- sources
with tab_sources:
    st.table(pd.DataFrame(REPORTS)[["company", "title", "fy", "file"]])
    st.caption("Page numbers are PDF page numbers (the number your PDF viewer shows), "
               "which can differ from the page numbers printed on the report.")
