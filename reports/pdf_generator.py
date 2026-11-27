"""Standardized ReportLab PDF report generator reproducing displayed website results (including charts)."""

from __future__ import annotations

import base64
import io
from datetime import datetime, timezone
from typing import Any, Sequence

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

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


def _decode_chart_image(data_url: str, max_w: float = 740.0, max_h: float = 250.0) -> Image | None:
    """Decode a base64 PNG data URL into a proportionally scaled ReportLab Image."""
    if not data_url or "," not in data_url:
        return None
    try:
        _, b64 = data_url.split(",", 1)
        raw = base64.b64decode(b64)
        bio = io.BytesIO(raw)
        ir = ImageReader(bio)
        iw, ih = ir.getSize()
        if iw <= 0 or ih <= 0:
            return None
        scale = min(max_w / iw, max_h / ih)
        bio.seek(0)
        return Image(bio, width=iw * scale, height=ih * scale)
    except Exception:
        return None


def build_analytics_pdf(
    title: str,
    subtitle: str,
    parameters: list[tuple[str, str]],
    summary_metrics: list[tuple[str, str]],
    table_headers: Sequence[str] = (),
    table_rows: Sequence[Sequence[Any]] = (),
    notes: Sequence[str] = (),
    pri_warning: bool = False,
    charts: Sequence[tuple[str, str]] = (),
    info_items: Sequence[tuple[str, str]] = (),
    tables: Sequence[dict[str, Any]] = (),
) -> bytes:
    """Build a standardized PDF report reproducing exact displayed results, charts, and tables."""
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
    sec_hdr = ParagraphStyle("SecHdr", parent=styles["Heading3"], fontSize=10, spaceBefore=6, spaceAfter=4, textColor=colors.HexColor("#141C24"))

    elements: list[Any] = [
        Paragraph(f"VKR Analysis — {title}", styles["Title"]),
        Paragraph(f"{subtitle} | Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", small),
        Spacer(1, 8),
    ]

    if parameters:
        p_rows = [[Paragraph(str(k), small), Paragraph(str(v), small)] for k, v in parameters]
        p_tbl = Table([["Parameter", "Value"]] + p_rows, colWidths=[180, 560])
        p_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDF1FF")),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
        ]))
        elements.extend([p_tbl, Spacer(1, 8)])

    if summary_metrics:
        m_rows = [[Paragraph(str(k), small), Paragraph(str(v), small)] for k, v in summary_metrics]
        m_tbl = Table([["Metric / KPI", "Value"]] + m_rows, colWidths=[220, 520])
        m_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#141C24")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
        ]))
        elements.extend([m_tbl, Spacer(1, 8)])

    if info_items:
        elements.append(Paragraph("Scheme Profile & Metadata", sec_hdr))
        i_rows = [[Paragraph(str(k), small), Paragraph(str(v), small)] for k, v in info_items]
        i_tbl = Table([["Field", "Details"]] + i_rows, colWidths=[200, 540])
        i_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F0F2EF")),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
        ]))
        elements.extend([i_tbl, Spacer(1, 8)])

    for c_title, c_url in charts:
        img = _decode_chart_image(c_url)
        if img is not None:
            elements.append(Paragraph(str(c_title), sec_hdr))
            elements.append(img)
            elements.append(Spacer(1, 8))

    all_tables: list[dict[str, Any]] = []
    if table_headers and table_rows:
        all_tables.append({"title": "", "headers": table_headers, "rows": table_rows})
    all_tables.extend(tables or [])

    for tbl_obj in all_tables:
        hdrs = tbl_obj.get("headers") or []
        rws = tbl_obj.get("rows") or []
        if not hdrs or not rws:
            continue
        if tbl_obj.get("title"):
            elements.append(Paragraph(str(tbl_obj["title"]), sec_hdr))
        data = [list(hdrs)] + [[str(c) for c in r] for r in rws[:120]]
        tbl = Table(data, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#141C24")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 7.2),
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
