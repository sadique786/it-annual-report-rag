"""Synthetic annual reports for two more sectors, so every sector pack is
measured on a report it has never seen:

  Tamarind Coast Bank Limited   banking, FY ending March 2026, ₹ crore
  Zenara Lifesciences Limited   pharma, calendar year 2025 (Jan-Dec), US$ million,
                                with one SCANNED page (an image, no text layer) to test OCR

Both companies are fictional and every figure is invented. Each report has an
answer key (questions) and a metrics truth file (for the extraction eval).
Also writes an XBRL instance for Vellora Textiles to test the cross-check.

Run:  python tests/fixtures/synthetic/make_sector_reports.py
Author: Sadique
"""
import csv
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

import make_report as base
from make_report import COVER, FONT, H1, H2, P, RS, SMALL, SUB, table

HERE = Path(__file__).resolve().parent


def scanned_page(title, paragraphs):
    """Render text to a bitmap, like a scanned page with no text layer."""
    W, H = 1240, 1754                                   # A4 at 150 dpi
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    fpath = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    big = ImageFont.truetype(fpath, 40) if Path(fpath).exists() else ImageFont.load_default()
    body = ImageFont.truetype(fpath, 26) if Path(fpath).exists() else ImageFont.load_default()
    y = 140
    d.text((110, y), title, font=big, fill=0)
    y += 90
    for para in paragraphs:
        line = ""
        for word in para.split():
            if d.textlength(line + " " + word, font=body) > W - 220:
                d.text((110, y), line.strip(), font=body, fill=0)
                y, line = y + 40, ""
            line += " " + word
        d.text((110, y), line.strip(), font=body, fill=0)
        y += 70
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return RLImage(buf, width=160 * mm, height=160 * mm * H / W)


def build(path, company, disclaimer, pages, unnumbered=2, scanned=()):
    def footer(canvas, doc):
        if doc.page in scanned:          # a real scan has no text layer at all
            return
        canvas.saveState()
        canvas.setFont(FONT, 7.5)
        canvas.setFillGray(0.5)
        canvas.drawString(18 * mm, 10 * mm, disclaimer)
        if doc.page > unnumbered:
            canvas.setFont(FONT, 9)
            canvas.drawRightString(192 * mm, 10 * mm, str(doc.page - unnumbered))
        canvas.restoreState()

    story = []
    for i, page in enumerate(pages):
        story += page
        if i < len(pages) - 1:
            story.append(PageBreak())
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=20 * mm,
                      bottomMargin=20 * mm, title=f"{company} (synthetic)", author="Synthetic test data"
                      ).build(story, onFirstPage=footer, onLaterPages=footer)


def cover(company, subtitle, disclaimer):
    return [Spacer(1, 70 * mm), Paragraph(company, COVER), Spacer(1, 8 * mm), Paragraph(subtitle, SUB),
            Spacer(1, 70 * mm), Paragraph(disclaimer + " This report exists only to test document "
                                          "question-answering software.", SMALL)]


def contents(items):
    return [Paragraph("Contents", H1)] + [Paragraph(f"{t} ........ page {i + 1}", P) for i, t in enumerate(items)]


# ------------------------------------------------------------------- bank
BANK = "Tamarind Coast Bank Limited"
BANK_D = f"SYNTHETIC TEST DOCUMENT. {BANK} is a fictional bank; all figures are invented."


def bank():
    secs = ["Managing Director's letter", "Key performance indicators", "Asset quality", "Deposits and liquidity",
            "Our people", "Directors' report", "Profit and loss account"]
    pages = [cover(BANK, "Annual Report 2025-26", BANK_D), contents(secs)]
    pages.append([Paragraph(secs[0], H1), Paragraph(
        "Dear shareholders, fiscal 2026 was a year of disciplined growth. Gross advances rose 14.2% to "
        f"{RS}1,42,380 crore and deposits grew 12.6% to {RS}1,68,940 crore. Our net interest margin was 3.62% "
        "for the year, and asset quality improved further.", P), Paragraph(
        "Meera Lakshmanan<br/>Managing Director and Chief Executive Officer", P)])
    pages.append([Paragraph(secs[1], H1), Paragraph("Standalone, as at or for the year ended 31 March", SMALL),
                  table([["Indicator", "FY 2026", "FY 2025"], ["Net interest margin (%)", "3.62", "3.48"],
                         ["Gross NPA ratio (%)", "2.14", "2.48"], ["Net NPA ratio (%)", "0.61", "0.77"],
                         ["CASA ratio (%)", "38.4", "36.9"], ["Capital adequacy ratio (%)", "16.9", "16.2"],
                         [f"Net profit ({RS} crore)", "2,186.5", "1,842.0"]], [90, 30, 30])])
    pages.append([Paragraph(secs[2], H1), Paragraph(
        "Gross non-performing assets fell to 2.14% of gross advances at 31 March 2026 from 2.48% a year earlier. "
        "The net NPA ratio was 0.61%. Recoveries and upgrades of 1,210 crore were higher than fresh slippages, "
        "and the provision coverage ratio, excluding technical write-offs, rose to 72.1%.", P)])
    pages.append([Paragraph(secs[3], H1), Paragraph(
        f"Total deposits reached {RS}1,68,940 crore. The CASA ratio, the share of current and savings account "
        "deposits in total deposits, improved to 38.4%. The liquidity coverage ratio averaged 121% during the "
        "fourth quarter, well above the regulatory minimum.", P)])
    pages.append([Paragraph(secs[4], H1), Paragraph(
        "At the end of the year the Bank had 24,650 employees across 1,284 branches. Women made up 31.5% of the "
        "workforce. Voluntary attrition was 14.8%.", P)])
    pages.append([Paragraph(secs[5], H1), Paragraph("Dividend", H2), Paragraph(
        f"The Board has recommended a dividend of {RS}4.20 per equity share for fiscal 2026, subject to the "
        "approval of shareholders and the Reserve Bank of India.", P), Paragraph("Capital adequacy", H2), Paragraph(
        "The capital adequacy ratio under Basel III was 16.9%, with a common equity tier 1 ratio of 14.3%.", P)])
    pages.append([Paragraph(secs[6], H1), Paragraph(f"Year ended 31 March ({RS} crore)", SMALL),
                  table([["Particulars", "FY 2026", "FY 2025"], ["Interest earned", "15,482.6", "13,610.4"],
                         ["Interest expended", "9,214.8", "8,195.7"], ["Net interest income", "6,267.8", "5,414.7"],
                         ["Other income", "1,905.3", "1,688.0"], ["Operating profit", "4,016.2", "3,402.9"],
                         ["Provisions and contingencies", "1,094.4", "945.2"], ["Net profit", "2,186.5", "1,842.0"]],
                        [80, 35, 35])])
    build(HERE / "TamarindCoast_AR_FY26.pdf", BANK, BANK_D, pages)
    key = [
        ("What was Tamarind Coast Bank's net interest margin?", [3, 4], ["3.62"]),
        ("What was the gross NPA ratio at the end of fiscal 2026?", [4, 5], ["2.14"]),
        ("What was the net NPA ratio?", [4, 5], ["0.61"]),
        ("What is the bank's CASA ratio?", [4, 6], ["38.4"]),
        ("How large are the bank's deposits?", [3, 6], ["1,68,940", "168940"]),
        ("What is the capital adequacy ratio?", [4, 8], ["16.9"]),
        ("How many branches does the bank have?", [7], ["1,284", "1284"]),
        ("What dividend did the Board recommend?", [8], ["4.20"]),
        ("Who is the Managing Director of Tamarind Coast Bank?", [3], ["Meera Lakshmanan"]),
        ("What was the bank's net interest income?", [9], ["6,267.8", "6267.8"]),
    ]
    un = ["What is Tamarind Coast Bank's share price target?", "How many credit cards did HDFC Bank issue?",
          "What was the bank's NIM in fiscal 2012?", "How many ATMs does the bank operate in Nepal?"]
    truth = [("nim", 3.62, "2026", 4), ("gnpa", 2.14, "2026", 4), ("nnpa", 0.61, "2026", 4), ("casa", 38.4, "2026", 4),
             ("crar", 16.9, "2026", 4), ("pat", 2186.5, "2026", 4), ("employees", 24650, "2026", 7),
             ("dividend_per_share", 4.20, "2026", 8), ("nim", 3.48, "2025", 4), ("gnpa", 2.48, "2025", 4)]
    return "TamarindCoast", key, un, truth


# ----------------------------------------------------------------- pharma
PHARMA = "Zenara Lifesciences Limited"
PHARMA_D = f"SYNTHETIC TEST DOCUMENT. {PHARMA} is a fictional company; all figures are invented."


def pharma():
    secs = ["Chief Executive's review", "Financial highlights", "Research and development", "United States generics",
            "Our people (scanned page)", "Board's report"]
    pages = [cover(PHARMA, "Annual Report 2025 (year ended 31 December 2025)", PHARMA_D), contents(secs)]
    pages.append([Paragraph(secs[0], H1), Paragraph(
        "Calendar year 2025 was our strongest year yet. Revenue from operations grew 9.2% to US$ 1,284.6 million, "
        "driven by new launches in the United States and steady growth in India. The EBITDA margin was 22.4%.", P),
        Paragraph("Dr. Ishaan Varkey<br/>Chief Executive Officer", P)])
    pages.append([Paragraph(secs[1], H1), Paragraph("Consolidated, US$ million unless stated otherwise", SMALL),
                  table([["Particulars", "2025", "2024"], ["Revenue from operations", "1,284.6", "1,176.2"],
                         ["EBITDA", "287.7", "250.5"], ["EBITDA margin (%)", "22.4", "21.3"],
                         ["Profit after tax", "171.3", "149.8"], ["R&D expenditure", "98.7", "90.1"]], [80, 35, 35])])
    pages.append([Paragraph(secs[2], H1), Paragraph(
        "We invested US$ 98.7 million in research and development during 2025, equal to 7.7% of revenue from "
        "operations. Our 1,140 scientists work at research centres in Hyderabad and Ahmedabad on complex generics, "
        "injectables and inhalation products.", P)])
    pages.append([Paragraph(secs[3], H1), Paragraph(
        "We filed 23 ANDAs with the US FDA during 2025 and received 17 final approvals, taking cumulative ANDA "
        "approvals to 186. North America contributed 46% of revenue from operations.", P)])
    pages.append([scanned_page(secs[4], [
        "At 31 December 2025 Zenara employed 9,870 people in 14 countries.",
        "Women made up 27.3% of our workforce. Voluntary attrition was 11.9% during the year.",
        "Every manufacturing site completed an external safety audit in 2025."])])
    pages.append([Paragraph(secs[5], H1), Paragraph(
        "The Board recommended a final dividend of US$ 0.12 per share. Halden & Mistry LLP were appointed as "
        "statutory auditors for a term of five years.", P)])
    build(HERE / "Zenara_AR_CY25.pdf", PHARMA, PHARMA_D, pages, scanned={7})
    key = [
        ("What was Zenara's revenue from operations in 2025?", [3, 4], ["1,284.6", "1284.6"]),
        ("How much did Zenara spend on R&D?", [4, 5], ["98.7"]),
        ("What share of revenue did Zenara spend on research?", [5], ["7.7"]),
        ("How many ANDAs did Zenara file in 2025?", [6], ["23"]),
        ("How many cumulative ANDA approvals does Zenara have?", [6], ["186"]),
        ("What was Zenara's EBITDA margin?", [3, 4], ["22.4"]),
        ("How many people did Zenara employ?", [7], ["9,870", "9870"]),
        ("Who is Zenara's Chief Executive Officer?", [3], ["Ishaan Varkey"]),
        ("What share of revenue came from North America?", [6], ["46"]),
    ]
    un = ["What is Zenara's share price?", "How many ANDAs did Sun Pharma file?",
          "What was Zenara's revenue in 2015?", "How many patients took part in Zenara's oncology trials?"]
    truth = [("revenue", 1284.6, "2025", 4), ("revenue_growth", 9.2, "2025", 3), ("rd_spend", 98.7, "2025", 5),
             ("rd_pct", 7.7, "2025", 5), ("anda_filings", 23, "2025", 6), ("ebitda_margin", 22.4, "2025", 4),
             ("pat", 171.3, "2025", 4), ("employees", 9870, "2025", 7), ("revenue", 1176.2, "2024", 4)]
    return "Zenara", key, un, truth


VELLORA_TRUTH = [("revenue", 4812.6, "2026", 7), ("revenue", 4390.2, "2025", 5), ("revenue_growth", 9.6, "2026", 7),
                 ("pat", 318.9, "2026", 7), ("eps", 21.26, "2026", 5), ("employees", 18430, "2026", 9),
                 ("dividend_per_share", 6.50, "2026", 10), ("ebitda_margin", 15.0, "2026", 7),
                 ("capacity_utilisation", 86, "2026", 6), ("capex", 410, "2026", 4), ("export_share", 47, "2026", 6)]

XBRL = """<?xml version="1.0" encoding="UTF-8"?>
<!-- SYNTHETIC XBRL instance for the fictional Vellora Textiles Limited (test data only). -->
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:in-capmkt="http://example.com/in-capmkt"
            xmlns:xbrldi="http://xbrl.org/2006/xbrldi">
  <xbrli:context id="FY26"><xbrli:entity><xbrli:identifier scheme="http://example.com">VELLORA</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2025-04-01</xbrli:startDate><xbrli:endDate>2026-03-31</xbrli:endDate></xbrli:period></xbrli:context>
  <xbrli:context id="FY25"><xbrli:entity><xbrli:identifier scheme="http://example.com">VELLORA</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2024-04-01</xbrli:startDate><xbrli:endDate>2025-03-31</xbrli:endDate></xbrli:period></xbrli:context>
  <xbrli:context id="FY26_HomeTextiles"><xbrli:entity><xbrli:identifier scheme="http://example.com">VELLORA</xbrli:identifier>
    <xbrli:segment><xbrldi:explicitMember dimension="in-capmkt:SegmentsAxis">HomeTextiles</xbrldi:explicitMember></xbrli:segment></xbrli:entity>
    <xbrli:period><xbrli:startDate>2025-04-01</xbrli:startDate><xbrli:endDate>2026-03-31</xbrli:endDate></xbrli:period></xbrli:context>
  <in-capmkt:RevenueFromOperations contextRef="FY26" unitRef="INR" decimals="-5">48126000000</in-capmkt:RevenueFromOperations>
  <in-capmkt:RevenueFromOperations contextRef="FY25" unitRef="INR" decimals="-5">43902000000</in-capmkt:RevenueFromOperations>
  <in-capmkt:RevenueFromOperations contextRef="FY26_HomeTextiles" unitRef="INR" decimals="-5">29100000000</in-capmkt:RevenueFromOperations>
  <in-capmkt:ProfitLossForPeriod contextRef="FY26" unitRef="INR" decimals="-5">3189000000</in-capmkt:ProfitLossForPeriod>
</xbrli:xbrl>
"""


def write_key(name, company, key, un, truth):
    items = [{"q": q, "company": company, "gold_pages": p, "expected": e, "answerable": True, "split": "sector"}
             for q, p, e in key] + [{"q": q, "company": company, "answerable": False, "split": "sector"} for q in un]
    (HERE / f"{name}_answer_key.json").write_text(json.dumps(items, indent=1, ensure_ascii=False))
    with open(HERE / f"{name}_metrics_truth.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["company", "metric_id", "value", "period", "page"])
        for mid, v, per, pg in truth:
            w.writerow([company, mid, v, per, pg])


if __name__ == "__main__":
    for fn, company in ((bank, "Tamarind Coast Bank"), (pharma, "Zenara")):
        name, key, un, truth = fn()
        write_key(name, company, key, un, truth)
    with open(HERE / "Vellora_metrics_truth.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["company", "metric_id", "value", "period", "page"])
        w.writerows([("Vellora", *row) for row in VELLORA_TRUTH])
    (HERE / "xbrl").mkdir(exist_ok=True)
    (HERE / "xbrl" / "Vellora.xml").write_text(XBRL)
    print("wrote bank, pharma, Vellora truth files and Vellora XBRL in", HERE)
