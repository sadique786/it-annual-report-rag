"""Generate a SYNTHETIC annual report PDF for a fictional company, plus an
answer key, to test whether the pipeline works on a report it has never seen.

Vellora Textiles Limited does not exist. Every name and number below is
invented. The company is deliberately NOT an IT company (a textile maker),
so the test also shows what breaks when the sector changes.

What the PDF exercises
  - a cover and contents page with no printed page number, so PDF page 3 is
    printed page 1 (tests printed-page detection)
  - the rupee sign, Indian digit grouping (₹4,812.6 crore, 18,430)
  - facts in prose AND facts only in tables (financial highlights, P&L, BRSR)
  - sector words the IT thesaurus doesn't know (capacity utilisation, EBITDA)
  - unanswerable questions (Vellora_answer_key.json, "answerable": false)

Run:  python tests/fixtures/synthetic/make_report.py
Author: Sadique
"""
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

HERE = Path(__file__).resolve().parent
OUT = HERE / "Vellora_AR_FY26.pdf"
KEY = HERE / "Vellora_answer_key.json"

# DejaVu has the ₹ glyph; fall back to Helvetica (and "Rs.") if it's missing
FONT, BOLD, RS = "Helvetica", "Helvetica-Bold", "Rs. "
for reg, bold in [("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                  ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf")]:
    if Path(reg).exists():
        pdfmetrics.registerFont(TTFont("Body", reg))
        pdfmetrics.registerFont(TTFont("BodyB", bold))
        FONT, BOLD, RS = "Body", "BodyB", "₹"
        break

H1 = ParagraphStyle("h1", fontName=BOLD, fontSize=18, leading=24, spaceAfter=10,
                    textColor=colors.HexColor("#1b3a5c"))
H2 = ParagraphStyle("h2", fontName=BOLD, fontSize=12.5, leading=17, spaceBefore=8, spaceAfter=4)
P = ParagraphStyle("p", fontName=FONT, fontSize=10, leading=14.5, spaceAfter=6)
SMALL = ParagraphStyle("s", fontName=FONT, fontSize=8, leading=10, textColor=colors.grey)
COVER = ParagraphStyle("c", fontName=BOLD, fontSize=30, leading=38, alignment=1,
                       textColor=colors.HexColor("#1b3a5c"))
SUB = ParagraphStyle("sub", parent=P, fontSize=13, leading=18, alignment=1)

COMPANY = "Vellora Textiles Limited"
DISCLAIMER = "SYNTHETIC TEST DOCUMENT. Vellora Textiles Limited is a fictional company; all figures are invented."
UNNUMBERED = 2   # cover + contents


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(FONT, 7.5)
    canvas.setFillColor(colors.grey)
    canvas.drawString(18 * mm, 10 * mm, DISCLAIMER)
    if doc.page > UNNUMBERED:
        canvas.setFont(FONT, 9)
        canvas.drawRightString(192 * mm, 10 * mm, str(doc.page - UNNUMBERED))
    canvas.restoreState()


def table(rows, widths):
    t = Table(rows, colWidths=[w * mm for w in widths])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT), ("FONTNAME", (0, 0), (-1, 0), BOLD),
        ("FONTSIZE", (0, 0), (-1, -1), 9), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
        ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.lightgrey),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


def build():
    s = []
    # PDF p1: cover (no printed number)
    s += [Spacer(1, 70 * mm), Paragraph(COMPANY, COVER), Spacer(1, 8 * mm),
          Paragraph("Integrated Annual Report 2025-26", SUB),
          Paragraph("Weaving a resilient future", SUB), Spacer(1, 60 * mm),
          Paragraph(DISCLAIMER + " This report exists only to test document question-answering software. "
                    "Any resemblance to a real company or person is coincidental.", SMALL), PageBreak()]
    # PDF p2: contents (no printed number)
    s += [Paragraph("Contents", H1)]
    for name, pg in [("Chairperson's message", 1), ("Managing Director and CEO's review", 2),
                     ("Financial highlights", 3), ("Management discussion and analysis: operations", 4),
                     ("Management discussion and analysis: financial performance", 5),
                     ("Risk management", 6), ("Human capital", 7), ("Board's report", 8),
                     ("Corporate governance report", 9),
                     ("Business responsibility and sustainability report (extract)", 10),
                     ("Consolidated statement of profit and loss", 11), ("Glossary", 12)]:
        s.append(Paragraph(f"{name} ........ page {pg}", P))
    s.append(PageBreak())

    # printed 1 / PDF 3
    s += [Paragraph("Chairperson's message", H1), Paragraph(
        "Dear shareholders, fiscal 2026 was a year of steady progress for Vellora Textiles Limited. "
        "Despite volatile cotton prices and weak demand in parts of Europe, your Company grew consolidated "
        f"revenue from operations by 9.6% to {RS}4,812.6 crore. Our home-textiles business, which sells "
        "bed linen and towels to large retailers, remained the main engine of growth.", P), Paragraph(
        "The Board remains committed to a balanced allocation of capital between growth, a strong balance "
        "sheet and fair returns to shareholders. I thank our 18,430 colleagues, our customers, our "
        "suppliers and you, our shareholders, for your continued trust.", P),
        Paragraph("Rohan Iyengar<br/>Chairperson", P), PageBreak()]
    # printed 2 / PDF 4
    s += [Paragraph("Managing Director and CEO's review", H1), Paragraph(
        "I am Anika Deshmane, and this is my third year as Managing Director and Chief Executive Officer "
        "of Vellora Textiles. Three priorities shaped our year: modernising our mills, deepening "
        "relationships with export customers, and reducing the water and energy we use per tonne of fabric.", P),
        Paragraph(f"During the year we invested {RS}410 crore in capital expenditure, mainly on 96 new air-jet "
                  "looms at our Bhilwara weaving unit and a rooftop solar plant of 14 MW. Exports accounted for "
                  "47% of revenue from operations, with the United States as our largest market.", P),
        Paragraph("Looking ahead, we will continue to focus on value-added products, automation and "
                  "sustainable fibres such as recycled polyester and organic cotton.", P), PageBreak()]
    # printed 3 / PDF 5: highlights table only
    s += [Paragraph("Financial highlights", H1),
          Paragraph(f"Consolidated, {RS} crore unless stated otherwise", SMALL), Spacer(1, 3 * mm),
          table([["Particulars", "FY 2026", "FY 2025"],
                 ["Revenue from operations", "4,812.6", "4,390.2"],
                 ["EBITDA", "722.4", "640.9"],
                 ["Profit after tax", "318.9", "276.4"],
                 [f"Earnings per share ({RS})", "21.26", "18.43"],
                 ["Net debt", "212.5", "301.7"],
                 ["Return on capital employed (%)", "14.1", "12.8"]], [80, 35, 35]),
          Spacer(1, 6 * mm),
          Paragraph("All figures are prepared under Indian Accounting Standards (Ind AS). Fiscal 2026 is "
                    "the year from 1 April 2025 to 31 March 2026.", P), PageBreak()]
    # printed 4 / PDF 6
    s += [Paragraph("Management discussion and analysis: operations", H1),
          Paragraph("Manufacturing footprint", H2), Paragraph(
        "Vellora operates four plants in India: two spinning mills at Coimbatore, a weaving unit at "
        "Bhilwara and a home-textiles processing plant at Vapi. Average capacity utilisation during "
        "fiscal 2026 was 86% in spinning and 78% in weaving, up from 81% and 72% in the previous year.", P),
        Paragraph("Markets", H2), Paragraph(
        "Exports were 47% of revenue from operations. The United States contributed 29% of revenue, "
        "Europe 12% and other export markets 6%. The domestic market contributed the remaining 53%.", P),
        PageBreak()]
    # printed 5 / PDF 7
    s += [Paragraph("Management discussion and analysis: financial performance", H1), Paragraph(
        f"Consolidated revenue from operations for fiscal 2026 was {RS}4,812.6 crore, compared with "
        f"{RS}4,390.2 crore in fiscal 2025, a growth of 9.6%. EBITDA was {RS}722.4 crore and the EBITDA "
        "margin was 15.0%. We define EBITDA margin as earnings before interest, tax, depreciation and "
        "amortisation divided by revenue from operations.", P), Paragraph(
        f"Profit after tax rose to {RS}318.9 crore. Net debt fell to {RS}212.5 crore at 31 March 2026 "
        "because strong operating cash flows more than covered capital expenditure.", P), PageBreak()]
    # printed 6 / PDF 8
    s += [Paragraph("Risk management", H1), Paragraph(
        "The Risk Management Committee reviews the following principal risks every quarter:", P)]
    for r in ["Raw material price volatility: cotton and polyester prices can move sharply within a season.",
              "Currency risk: about half of revenue is earned in US dollars and euros; we hedge up to 70% of "
              "expected export receivables for the next twelve months.",
              "Energy and water availability at our mills.",
              "Customer concentration: our five largest customers contributed 38% of revenue.",
              "Compliance with labour and environmental regulations in India and in export markets."]:
        s.append(Paragraph("• " + r, P))
    s.append(PageBreak())
    # printed 7 / PDF 9
    s += [Paragraph("Human capital", H1), Paragraph(
        "As of 31 March 2026, Vellora employed 18,430 people, of whom 41.2% were women. Voluntary "
        "attrition among permanent employees was 9.8% for fiscal 2026, compared with 11.5% a year earlier. "
        "We trained 12,600 employees on safety, quality and new machinery during the year.", P), PageBreak()]
    # printed 8 / PDF 10
    s += [Paragraph("Board's report", H1), Paragraph("Dividend", H2), Paragraph(
        f"The Board of Directors, at its meeting held on May 8, 2026, recommended a final dividend of {RS}6.50 "
        "per equity share for the financial year ended March 31, 2026, subject to shareholders' approval.", P),
        Paragraph("Statutory auditors", H2), Paragraph(
        "Kestrel & Rao LLP, Chartered Accountants, were re-appointed as the statutory auditors of the "
        "Company for a second term of five years at the annual general meeting held in 2024.", P),
        PageBreak()]
    # printed 9 / PDF 11: board table
    s += [Paragraph("Corporate governance report", H1), Paragraph(
        "The Board has seven directors, of whom four are independent. The roles of Chairperson and "
        "Managing Director are held by different people.", P),
        table([["Director", "Category", "Board meetings attended"],
               ["Rohan Iyengar", "Chairperson, Non-executive", "6 of 6"],
               ["Anika Deshmane", "Managing Director and CEO", "6 of 6"],
               ["Farah Kidwai", "Independent", "5 of 6"],
               ["Suresh Menon", "Independent", "6 of 6"],
               ["Lalita Bhosle", "Independent", "6 of 6"],
               ["Daniel Fernandes", "Independent", "4 of 6"],
               ["Kavya Raman", "Executive Director and CFO", "6 of 6"]], [55, 70, 45]), PageBreak()]
    # printed 10 / PDF 12: BRSR table only for CSR
    s += [Paragraph("Business responsibility and sustainability report (extract)", H1),
          table([["Indicator", "FY 2026", "FY 2025"],
                 ["Permanent employees (number)", "18,430", "17,910"],
                 ["Women among permanent employees (%)", "41.2", "39.8"],
                 ["Water withdrawn per tonne of fabric (kilolitres)", "61.4", "68.0"],
                 ["Share of renewable electricity (%)", "34", "22"],
                 [f"CSR spend ({RS} crore)", "6.8", "5.9"]], [95, 30, 30]), PageBreak()]
    # printed 11 / PDF 13: P&L table
    s += [Paragraph("Consolidated statement of profit and loss", H1),
          Paragraph(f"For the year ended 31 March 2026 ({RS} crore)", SMALL), Spacer(1, 3 * mm),
          table([["Particulars", "FY 2026", "FY 2025"],
                 ["Revenue from operations", "4,812.6", "4,390.2"], ["Other income", "38.7", "29.5"],
                 ["Total income", "4,851.3", "4,419.7"], ["Cost of materials consumed", "2,611.0", "2,421.8"],
                 ["Employee benefits expense", "596.8", "548.3"], ["Finance costs", "41.2", "52.6"],
                 ["Depreciation and amortisation", "214.7", "198.1"], ["Other expenses", "920.5", "808.7"],
                 ["Profit before tax", "427.1", "371.2"], ["Tax expense", "108.2", "94.8"],
                 ["Profit for the year", "318.9", "276.4"]], [80, 35, 35]), PageBreak()]
    # printed 12 / PDF 14
    s += [Paragraph("Glossary", H1)]
    for t, d in [("EBITDA", "Earnings before interest, tax, depreciation and amortisation."),
                 ("Capacity utilisation", "Actual production divided by installed capacity."),
                 ("Net debt", "Borrowings minus cash, cash equivalents and liquid investments."),
                 ("CSR", "Corporate social responsibility spending under Section 135 of the Companies Act, 2013.")]:
        s.append(Paragraph(f"<b>{t}</b>: {d}", P))

    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=20 * mm, bottomMargin=20 * mm, title=f"{COMPANY} Annual Report 2025-26 (synthetic)",
                            author="Synthetic test data")
    doc.build(s, onFirstPage=footer, onLaterPages=footer)


# Answer key. pages = PDF pages (what a viewer shows). where = prose or table only.
KEY_ROWS = [
    ("What was Vellora's consolidated revenue from operations in fiscal 2026?", [5, 7, 13], ["4,812.6", "4812.6"], "prose+table"),
    ("By how much did Vellora's revenue grow in fiscal 2026?", [3, 7], ["9.6"], "prose"),
    ("What was Vellora's EBITDA margin?", [7], ["15.0"], "prose"),
    ("Who is the Managing Director and CEO of Vellora?", [4, 11], ["Anika Deshmane"], "prose+table"),
    ("Who is the Chairperson of Vellora?", [3, 11], ["Rohan Iyengar"], "prose+table"),
    ("How many people did Vellora employ at the end of the year?", [3, 9, 12], ["18,430", "18430"], "prose+table"),
    ("What was Vellora's voluntary attrition in fiscal 2026?", [9], ["9.8"], "prose"),
    ("What share of Vellora's employees are women?", [9, 12], ["41.2"], "prose+table"),
    ("What was capacity utilisation in weaving?", [6], ["78"], "prose"),
    ("What share of revenue came from exports?", [4, 6], ["47"], "prose"),
    ("What final dividend did the Board recommend?", [10], ["6.50"], "prose"),
    ("Who are the statutory auditors of Vellora?", [10], ["Kestrel"], "prose"),
    ("How much capital expenditure did Vellora incur?", [4], ["410"], "prose"),
    ("What was the earnings per share in FY 2026?", [5], ["21.26"], "table only"),
    ("How much did Vellora spend on CSR?", [12], ["6.8"], "table only"),
    ("What were Vellora's finance costs?", [13], ["41.2"], "table only"),
]
UNANSWERABLE = [
    "What is Vellora's share price target for 2027?",
    "How many employees does Wipro have?",
    "What was Vellora's revenue in fiscal 2019?",
    "How many patents does Vellora hold?",
    "What was the CFO's salary?",
]


if __name__ == "__main__":
    build()
    key = [{"q": q, "company": "Vellora", "gold_pages": p, "expected": e, "where": w, "answerable": True}
           for q, p, e, w in KEY_ROWS]
    key += [{"q": q, "company": "Vellora", "answerable": False} for q in UNANSWERABLE]
    KEY.write_text(json.dumps(key, indent=1, ensure_ascii=False))
    print(f"wrote {OUT} and {KEY} ({len(KEY_ROWS)} answerable, {len(UNANSWERABLE)} unanswerable)")
