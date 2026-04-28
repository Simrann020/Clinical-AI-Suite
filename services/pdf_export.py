from __future__ import annotations

import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

_PRIMARY = colors.HexColor("#0d47a1")
_MUTED = colors.HexColor("#718096")
_BORDER = colors.HexColor("#e2e8f0")
_BG = colors.HexColor("#f0f4f8")
_BG_BLUE = colors.HexColor("#dbeafe")


def _styles() -> dict:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("CTitle", parent=base["Heading1"], fontSize=18, textColor=_PRIMARY, spaceAfter=4),
        "h2": ParagraphStyle("CH2", parent=base["Heading2"], fontSize=12, textColor=colors.HexColor("#1a202c"), spaceBefore=14, spaceAfter=4),
        "h3": ParagraphStyle("CH3", parent=base["Heading3"], fontSize=10, textColor=_PRIMARY, spaceBefore=8, spaceAfter=2),
        "body": ParagraphStyle("CBody", parent=base["Normal"], fontSize=9, leading=14),
        "muted": ParagraphStyle("CMuted", parent=base["Normal"], fontSize=8, textColor=_MUTED, leading=12),
        "quote": ParagraphStyle("CQuote", parent=base["Normal"], fontSize=9, leading=14, leftIndent=12, borderPad=6, backColor=colors.HexColor("#f8faff")),
    }


def generate_pdf(report: dict, patient: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter,
        rightMargin=0.75 * inch, leftMargin=0.75 * inch,
        topMargin=0.75 * inch, bottomMargin=0.5 * inch,
    )
    s = _styles()
    story = []

    # ── Title ──────────────────────────────────────────────────────
    story.append(Paragraph("Clinical Trial Match Report", s["title"]))
    story.append(Paragraph(f"Generated {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')} · Clinical Trial Matching Agent v1", s["muted"]))
    story.append(HRFlowable(width="100%", thickness=1, color=_BORDER, spaceAfter=10))

    # ── Patient profile ─────────────────────────────────────────────
    story.append(Paragraph("Patient Profile", s["h2"]))
    pt_rows = [
        ["Patient ID", patient.get("patient_id", "N/A"), "Diagnosis", patient.get("diagnosis", "N/A")],
        ["Age", str(patient.get("age", "N/A")), "ECOG Status", str(patient.get("ecog_status", "N/A"))],
        ["Location", patient.get("location", "N/A"), "Mutations", ", ".join(patient.get("mutation_profile", []) or ["None"])],
        ["Prior Treatments", ", ".join(patient.get("prior_treatments", []) or ["None"]), "", ""],
    ]
    pt_table = Table(pt_rows, colWidths=[1.3 * inch, 2.4 * inch, 1.3 * inch, 2.4 * inch])
    pt_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), _BG), ("BACKGROUND", (2, 0), (2, -1), _BG),
        ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.5, _BORDER),
        ("PADDING", (0, 0), (-1, -1), 6), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"), ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
    ]))
    story.append(pt_table)
    story.append(Spacer(1, 6))

    # ── Summary ─────────────────────────────────────────────────────
    story.append(Paragraph("Summary", s["h2"]))
    story.append(Paragraph(report.get("summary", ""), s["body"]))
    story.append(HRFlowable(width="100%", thickness=0.5, color=_BORDER, spaceBefore=10, spaceAfter=4))

    # ── Top trials ──────────────────────────────────────────────────
    story.append(Paragraph("Top Matched Trials", s["h2"]))
    for i, ti in enumerate(report.get("top_trials", []), 1):
        trial = ti.get("trial", {})
        story.append(Paragraph(f"{i}. {trial.get('nct_id', '')} — {trial.get('title', '')}", s["h3"]))

        meta = [["Score", f"{ti.get('score', 0):.2f}", "Confidence", f"{ti.get('confidence', 0):.2f}",
                 "Phase", trial.get("phase", "N/A"), "Status", trial.get("status", "N/A")]]
        mt = Table(meta, colWidths=[0.65*inch, 0.7*inch, 0.85*inch, 0.7*inch, 0.55*inch, 1.1*inch, 0.65*inch, 1.4*inch])
        mt.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("BACKGROUND", (0, 0), (0, 0), _BG_BLUE), ("BACKGROUND", (2, 0), (2, 0), _BG_BLUE),
            ("BACKGROUND", (4, 0), (4, 0), _BG_BLUE), ("BACKGROUND", (6, 0), (6, 0), _BG_BLUE),
            ("GRID", (0, 0), (-1, -1), 0.5, _BORDER), ("PADDING", (0, 0), (-1, -1), 5),
            ("FONTNAME", (0, 0), (0, 0), "Helvetica-Bold"), ("FONTNAME", (2, 0), (2, 0), "Helvetica-Bold"),
            ("FONTNAME", (4, 0), (4, 0), "Helvetica-Bold"), ("FONTNAME", (6, 0), (6, 0), "Helvetica-Bold"),
        ]))
        story.append(mt)

        if trial.get("url"):
            story.append(Paragraph(trial["url"], s["muted"]))

        # LLM reasoning
        elig = next((e for e in report.get("eligibility_summary", []) if e.get("nct_id") == trial.get("nct_id")), None)
        if elig and elig.get("clinical_reasoning"):
            story.append(Paragraph(f"Clinical reasoning: {elig['clinical_reasoning']}", s["quote"]))

        story.append(Spacer(1, 6))

    # ── Evidence ─────────────────────────────────────────────────────
    evidence = report.get("evidence", [])
    if evidence:
        story.append(HRFlowable(width="100%", thickness=0.5, color=_BORDER, spaceBefore=6, spaceAfter=4))
        story.append(Paragraph("PubMed Evidence", s["h2"]))
        for ev in evidence:
            story.append(Paragraph(f"• {ev.get('title', '')}", s["body"]))
            snippet = ev.get("abstract_snippet", "")
            if snippet and snippet != "Summary retrieved from PubMed metadata.":
                story.append(Paragraph(f"  {snippet}", s["muted"]))
            story.append(Paragraph(
                f"  {ev.get('nct_id', '')} · Quality: {ev.get('evidence_quality', 'low')} · {ev.get('source_url', '')}",
                s["muted"],
            ))
            story.append(Spacer(1, 4))

    # ── Footer ──────────────────────────────────────────────────────
    story.append(HRFlowable(width="100%", thickness=0.5, color=_BORDER, spaceBefore=12, spaceAfter=4))
    story.append(Paragraph(
        "For informational purposes only. Not a substitute for clinical judgment. "
        "Verify eligibility at clinicaltrials.gov.",
        s["muted"],
    ))

    doc.build(story)
    return buf.getvalue()
