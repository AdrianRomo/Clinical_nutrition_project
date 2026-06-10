"""PDF (ReportLab) and JSON export for a screening result."""

import io
from datetime import date

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

DISCLAIMER = (
    "Decision support only. This report supports nutrition risk screening and does "
    "not replace clinical judgment or local hospital policy. Scoring is deterministic "
    "(no AI). Not a certified medical device."
)

BRAND = colors.HexColor("#2563eb")
INK = colors.HexColor("#0f172a")
MUTED = colors.HexColor("#64748b")
HAIR = colors.HexColor("#e2e8f0")
_RISK_COLORS = {
    "high": ("#fef2f2", "#b91c1c"),
    "medium": ("#fffbeb", "#b45309"),
    "low": ("#ecfdf5", "#047857"),
}


def screening_json_dict(screening):
    """Placeholder EHR payload (future HL7/FHIR target)."""
    p = screening.patient
    return {
        "patient": {
            "mrn": p.mrn,
            "first_name": p.first_name,
            "last_name": p.last_name,
            "date_of_birth": p.date_of_birth.isoformat(),
            "ward": p.ward,
            "room_bed": p.room_bed,
        },
        "screening_type": screening.screening_type,
        "total_score": screening.total_score,
        "risk_category": screening.risk_category,
        "referral_created": screening.referral_created,
        "referral_status": (
            screening.referrals.first().status if screening.referrals.exists() else None
        ),
        "reassessment_due": (
            screening.reassessment_due.isoformat() if screening.reassessment_due else None
        ),
        "created_at": screening.created_at.isoformat(),
        "raw_answers": screening.answers,
        "score_breakdown": screening.score_breakdown,
        "_note": "Placeholder export. Not a validated HL7/FHIR resource.",
    }


def _kv_table(rows, styles, label_w=2.0):
    data = [[Paragraph(f"{k}", styles["kv_label"]), Paragraph(str(v), styles["kv_value"])]
            for k, v in rows]
    t = Table(data, colWidths=[label_w * inch, (6.5 - label_w) * inch])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, HAIR),
    ]))
    return t


def _section(title, styles):
    return Paragraph(title.upper(), styles["section"])


def _styles():
    s = getSampleStyleSheet()
    s.add(ParagraphStyle("brand", parent=s["Title"], fontSize=18, textColor=INK,
                         spaceAfter=0, alignment=0))
    s.add(ParagraphStyle("sub", parent=s["Normal"], fontSize=9, textColor=MUTED))
    s.add(ParagraphStyle("sub_r", parent=s["Normal"], fontSize=9, textColor=MUTED,
                         alignment=TA_RIGHT))
    s.add(ParagraphStyle("section", parent=s["Heading2"], fontSize=10, textColor=BRAND,
                         spaceBefore=14, spaceAfter=4, leading=12))
    s.add(ParagraphStyle("kv_label", parent=s["Normal"], fontSize=9.5, textColor=MUTED))
    s.add(ParagraphStyle("kv_value", parent=s["Normal"], fontSize=9.5, textColor=INK,
                         fontName="Helvetica-Bold"))
    s.add(ParagraphStyle("disc", parent=s["Italic"], fontSize=7.5, textColor=MUTED,
                         leading=10))
    return s


def _header(screening, styles):
    p = screening.patient
    left = Paragraph(
        '<font color="#2563eb"><b>Nutrition Risk Queue</b></font><br/>'
        '<font size="8" color="#64748b">Malnutrition Screening Report</font>',
        styles["sub"],
    )
    right = Paragraph(
        f"Generated {date.today().isoformat()}<br/>Screening #{screening.pk}",
        styles["sub_r"],
    )
    t = Table([[left, right]], colWidths=[3.9 * inch, 2.6 * inch])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 1.5, BRAND),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def _risk_banner(screening, styles):
    risk = (screening.risk_category or "").lower()
    bg_hex, fg_hex = _RISK_COLORS.get(risk, ("#f1f5f9", "#0f172a"))
    label = Paragraph(
        f'<font color="{fg_hex}" size="13"><b>{screening.get_risk_category_display().upper()} RISK</b></font>'
        f'<br/><font size="8" color="#64748b">{screening.get_screening_type_display()}</font>',
        styles["sub"],
    )
    score = Paragraph(
        f'<para align="right"><font color="{fg_hex}" size="22"><b>{screening.total_score}</b></font>'
        f'<br/><font size="7" color="#64748b">TOTAL SCORE</font></para>',
        styles["sub"],
    )
    t = Table([[label, score]], colWidths=[4.3 * inch, 2.2 * inch])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg_hex)),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor(fg_hex)),
        ("ROUNDEDCORNERS", [6, 6, 6, 6]),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    return t


def screening_pdf_bytes(screening):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=f"Screening {screening.pk}",
                            topMargin=0.7 * inch, bottomMargin=0.7 * inch,
                            leftMargin=0.9 * inch, rightMargin=0.9 * inch)
    styles = _styles()
    p = screening.patient
    referral = screening.referrals.first()
    story = [
        _header(screening, styles),
        Spacer(1, 12),
        _risk_banner(screening, styles),
        Spacer(1, 4),
        _section("Patient", styles),
        _kv_table([
            ("Patient", p.full_name),
            ("MRN", p.mrn),
            ("Date of birth", f"{p.date_of_birth.isoformat()}  (age {p.age()})"),
            ("Sex", p.get_sex_display()),
            ("Ward / Room-bed", f"{p.ward or '—'} / {p.room_bed or '—'}"),
            ("Admission date", p.admission_date.isoformat()),
        ], styles),
        _section("Screening result", styles),
        _kv_table([
            ("Screening type", screening.get_screening_type_display()),
            ("Screening date", screening.created_at.strftime("%Y-%m-%d %H:%M")),
            ("Screener", screening.screener.get_username() if screening.screener else "—"),
            ("Risk category", screening.get_risk_category_display()),
            ("Recommended action", screening.recommended_action or "—"),
            ("Dietitian referral", "Created automatically" if screening.referral_created else "Not required"),
            ("Referral status", referral.get_status_display() if referral else "—"),
            ("Reassessment due", screening.reassessment_due.isoformat()
             if screening.reassessment_due else "—"),
        ], styles),
        _section("Score breakdown", styles),
        _kv_table([(i["label"], i["value"])
                   for i in screening.score_breakdown.get("items", [])], styles, label_w=3.6),
    ]

    if screening.notes:
        story += [_section("Notes", styles), Paragraph(screening.notes, styles["Normal"])]

    story += [Spacer(1, 22), Paragraph(DISCLAIMER, styles["disc"])]
    doc.build(story)
    return buf.getvalue()
