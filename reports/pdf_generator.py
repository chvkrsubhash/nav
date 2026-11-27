"""Standardized ReportLab PDF report generator reproducing displayed website results."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any, Sequence

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DISCLAIMER_TEXT = (
    "VKR Analysis is an independent financial research and educational platform. It does not provide "
    "investment advice, personalized recommendations, brokerage services or mutual fund distribution services. "
    "Historical performance does not guarantee future returns. Mutual fund investments are subject to market risks. "
    "Market index comparisons may use Price Return Indices (PRI) rather than Total Return Indices (TRI)."
)


def _add_page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawRightString(doc.pagesize[0] - 28, 16, f"VKR Analysis — Data. Research. Clarity. | Page {doc.page}")
    canvas.restoreState()


def build_analytics_pdf(
    title: str,
    subtitle: str,
    parameters: list[tuple[str, str]],
    summary_metrics: list[tuple[str, str]],
    table_headers: Sequence[str],
    table_rows: Sequence[Sequence[Any]],
    notes: Sequence[str] = (),
    pri_warning: bool = False,
) -> bytes:
    """Build a standardized PDF report reproducing exact displayed results with page numbers."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=28,
        rightMargin=28,
        topMargin=26,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    small = ParagraphStyle("SmallNote", parent=styles["Normal"], fontSize=8, leading=11, textColor=colors.HexColor("#475569"))

    elements = [
        Paragraph(f"VKR Analysis — {title}", styles["Title"]),
        Paragraph(f"{subtitle} | Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", small),
        Spacer(1, 8),
    ]

    if parameters:
        p_rows = [[k, v] for k, v in parameters]
        p_tbl = Table([["Parameter", "Value"]] + p_rows, colWidths=[160, 560])
        p_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDF1FF")),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
        ]))
        elements.extend([p_tbl, Spacer(1, 8)])

    if summary_metrics:
        m_rows = [[k, v] for k, v in summary_metrics]
        m_tbl = Table([["Metric", "Result"]] + m_rows, colWidths=[220, 500])
        m_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#141C24")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
        ]))
        elements.extend([m_tbl, Spacer(1, 10)])

    if table_headers and table_rows:
        data = [list(table_headers)] + [[str(c) for c in r] for r in table_rows[:120]]
        tbl = Table(data, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#141C24")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
        ]))
        elements.extend([tbl, Spacer(1, 10)])

    if pri_warning:
        elements.append(Paragraph("<b>PRI vs TRI Notice:</b> Validated Indian market index values are Price Return Indices (PRI), which exclude reinvested dividends, unlike mutual fund Growth NAVs.", small))
        elements.append(Spacer(1, 4))

    for n in notes:
        elements.append(Paragraph(n, small))

    elements.append(Spacer(1, 6))
    elements.append(Paragraph(f"<b>Disclaimer:</b> {DISCLAIMER_TEXT}", small))

    doc.build(elements, onFirstPage=_add_page_number, onLaterPages=_add_page_number)
    buf.seek(0)
    return buf.read()

