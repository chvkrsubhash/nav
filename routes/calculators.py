"""Module 08: Investment Calculators (SIP, Lump Sum, SWP) + CSV & PDF exports."""

from __future__ import annotations

import csv
import io
from datetime import date
from flask import Blueprint, Response, jsonify, render_template, request
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from analytics.calculators import (
    lumpsum_historical,
    lumpsum_hypothetical,
    sip_historical,
    sip_hypothetical,
    swp_historical,
    swp_hypothetical,
)
from analytics.screener import sanitize_csv_cell
from database.queries import get_nav_series, get_scheme_info
from database.schema import load_dataset_metadata

calculators_bp = Blueprint("calculators", __name__)


def _run_calculation(payload: dict) -> dict:
    calc_type = (payload.get("calculator") or "sip").lower()
    mode = (payload.get("mode") or "hypothetical").lower()

    if mode == "hypothetical":
        years = int(payload.get("years", 10))
        rate = float(payload.get("expected_return", 12.0))
        if calc_type == "sip":
            amt = float(payload.get("monthly_amount", 10000))
            timing = payload.get("contribution_timing", "beginning")
            return sip_hypothetical(amt, years, rate, timing)
        if calc_type == "lumpsum":
            amt = float(payload.get("initial_amount", 100000))
            return lumpsum_hypothetical(amt, years, rate)
        if calc_type == "swp":
            amt = float(payload.get("initial_amount", 1000000))
            w_amt = float(payload.get("monthly_withdrawal", 10000))
            return swp_hypothetical(amt, w_amt, years, rate)
        raise ValueError("Unsupported calculator type.")

    # Historical NAV-based simulation
    scheme_code = int(payload.get("scheme_code"))
    start_date = date.fromisoformat(payload.get("start_date"))
    end_date = date.fromisoformat(payload.get("end_date"))
    info = get_scheme_info(scheme_code)
    if not info:
        raise ValueError("Selected mutual fund scheme not found in dataset.")

    dates, adj_navs, _ = get_nav_series(scheme_code, start_date=start_date, end_date=end_date)
    if len(dates) < 2:
        raise ValueError("Insufficient historical NAV observations in the selected date range.")

    if calc_type == "sip":
        amt = float(payload.get("monthly_amount", 10000))
        res = sip_historical(dates, adj_navs, start_date, end_date, amt)
    elif calc_type == "lumpsum":
        amt = float(payload.get("initial_amount", 100000))
        res = lumpsum_historical(dates, adj_navs, start_date, end_date, amt)
    elif calc_type == "swp":
        amt = float(payload.get("initial_amount", 1000000))
        w_amt = float(payload.get("monthly_withdrawal", 10000))
        res = swp_historical(dates, adj_navs, start_date, end_date, amt, w_amt)
    else:
        raise ValueError("Unsupported calculator type.")

    res["scheme_name"] = info["scheme_name"]
    res["scheme_code"] = scheme_code
    return res


@calculators_bp.route("/calculators")
def index():
    meta = load_dataset_metadata()
    return render_template("calculators.html", active_page="calculators", meta=meta)


@calculators_bp.route("/api/calculators/run", methods=["POST"])
def api_run():
    payload = request.get_json(silent=True) or {}
    try:
        result = _run_calculation(payload)
        return jsonify(result)
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400


@calculators_bp.route("/api/calculators/export/csv", methods=["POST"])
def api_export_csv():
    payload = request.get_json(silent=True) or {}
    try:
        res = _run_calculation(payload)
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Mutual Fund Analytics - Calculator Export"])
    writer.writerow(["Calculator", sanitize_csv_cell(res["calculator"])])
    writer.writerow(["Mode", sanitize_csv_cell(res["mode"].title())])
    if res["mode"] == "historical":
        writer.writerow(["Scheme", sanitize_csv_cell(f"{res.get('scheme_name')} ({res.get('scheme_code')})")])
        writer.writerow(["Total Invested (INR)", res.get("total_invested")])
        writer.writerow(["Total Withdrawals (INR)", res.get("total_withdrawals")])
        writer.writerow(["Final Value (INR)", res.get("final_value")])
        writer.writerow(["Gain / Loss (INR)", res.get("gain_loss")])
        writer.writerow(["XIRR (%)", f"{res['xirr']*100:.2f}%" if res.get("xirr") is not None else "N/A"])
        writer.writerow([])
        writer.writerow(["Scheduled Date", "Transaction Date", "Type", "Amount (INR)", "NAV", "Units", "Cumulative Units", "Market Value (INR)"])
        for tx in res.get("transactions", []):
            writer.writerow([
                tx["scheduled_date"], tx["transaction_date"], sanitize_csv_cell(tx["type"]),
                tx["amount"], tx["nav"], tx["units"], tx["cumulative_units"], tx["market_value"]
            ])
    else:
        if "yearly_breakdown" in res:
            writer.writerow(["Year", "Invested (INR)", "Estimated Value (INR)", "Estimated Gain (INR)"])
            for row in res["yearly_breakdown"]:
                writer.writerow([row["year"], row["invested"], row["value"], row["gain"]])
        elif "schedule" in res:
            writer.writerow(["Month", "Opening Balance", "Interest Earned", "Withdrawal", "Closing Balance"])
            for row in res["schedule"]:
                writer.writerow([row["month"], row["opening_balance"], row["interest_earned"], row["withdrawal"], row["closing_balance"]])

    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=calculator_report.csv"},
    )


@calculators_bp.route("/api/calculators/export/pdf", methods=["POST"])
def api_export_pdf():
    payload = request.get_json(silent=True) or {}
    try:
        res = _run_calculation(payload)
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title="Mutual Fund Calculator Report")
    styles = getSampleStyleSheet()
    elements = []

    mode_label = "Historical NAV-Based Simulation" if res["mode"] == "historical" else "Hypothetical Expected-Return Estimate"
    elements.append(Paragraph(f"{res['calculator']} Report — {mode_label}", styles["Title"]))
    elements.append(Spacer(1, 10))
    elements.append(
        Paragraph(
            "Disclaimer: This report is generated for personal research and educational purposes only. "
            "Neither hypothetical estimates nor historical simulations guarantee future investment outcomes.",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 14))

    if res["mode"] == "historical":
        summary_data = [
            ["Metric", "Value"],
            ["Scheme", f"{res.get('scheme_name', '')} ({res.get('scheme_code', '')})"],
            ["Total Invested (INR)", f"{res.get('total_invested', 0):,.2f}"],
            ["Total Withdrawals (INR)", f"{res.get('total_withdrawals', 0):,.2f}"],
            ["Remaining Units", f"{res.get('remaining_units', 0):,.4f}"],
            ["Final Value (INR)", f"{res.get('final_value', 0):,.2f}"],
            ["Gain / Loss (INR)", f"{res.get('gain_loss', 0):,.2f}"],
            ["XIRR", f"{res['xirr']*100:.2f}%" if res.get("xirr") is not None else "N/A"],
        ]
    else:
        summary_data = [
            ["Metric", "Value"],
            ["Calculator", res["calculator"]],
            ["Duration (Years)", str(res.get("years"))],
            ["Expected Annual Return", f"{res.get('expected_annual_return_pct')}%"],
            ["Total Invested / Initial (INR)", f"{res.get('total_invested', res.get('initial_investment', 0)):,.2f}"],
            ["Estimated Final / Remaining Value (INR)", f"{res.get('estimated_value', res.get('remaining_value', 0)):,.2f}"],
            ["Estimated Gain / Loss (INR)", f"{res.get('estimated_gain', res.get('estimated_gain_loss', 0)):,.2f}"],
        ]

    t = Table(summary_data, colWidths=[220, 280])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(t)
    doc.build(elements)

    pdf_bytes = buf.getvalue()
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": "attachment; filename=calculator_report.pdf"},
    )

