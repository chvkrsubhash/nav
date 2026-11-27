"""Module 08 (Advanced): SIP Performance & Monthly Investment Analysis."""

from __future__ import annotations

import csv
import io
from datetime import date
from flask import Blueprint, Response, jsonify, render_template, request
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from analytics.sip_analysis import analyze_historical_sip, sip_rolling_consistency
from database.queries import get_nav_series, get_scheme_info, resolve_duration_dates
from database.schema import load_dataset_metadata, load_nav_adjustments
from routes.calculators import sanitize_csv_cell

sip_analysis_bp = Blueprint("sip_analysis", __name__)


def _execute_sip_request(payload: dict) -> dict:
    try:
        scheme_code = int(payload.get("scheme_code"))
    except (TypeError, ValueError):
        raise ValueError("Select a valid mutual fund scheme.")

    info = get_scheme_info(scheme_code)
    if not info:
        raise ValueError("Selected scheme not found in dataset.")

    monthly_amount = float(payload.get("monthly_amount", 5000))
    investment_day = int(payload.get("investment_day", 1))
    step_up_pct = float(payload.get("step_up_pct", 0.0) or 0.0)
    duration = payload.get("duration", "5Y")

    meta = load_dataset_metadata()
    max_date = date.fromisoformat(meta["max_date"]) if meta.get("max_date") else None
    custom_start = payload.get("start_date")
    custom_end = payload.get("end_date")
    val_date_str = payload.get("valuation_date")

    if custom_start and custom_end:
        start_dt = date.fromisoformat(custom_start)
        end_dt = date.fromisoformat(custom_end)
    else:
        start_dt, end_dt = resolve_duration_dates(duration, max_date, custom_start, custom_end)
        if start_dt is None and info.get("first_nav_date"):
            start_dt = date.fromisoformat(info["first_nav_date"])
        if end_dt is None and info.get("latest_nav_date"):
            end_dt = date.fromisoformat(info["latest_nav_date"])

    if not start_dt or not end_dt:
        raise ValueError("Select valid start and end dates.")

    val_dt = date.fromisoformat(val_date_str) if val_date_str else end_dt
    dates, adj_navs, _ = get_nav_series(scheme_code, start_date=start_dt, end_date=val_dt)
    if len(dates) < 2:
        raise ValueError("Insufficient NAV observations for the selected period.")

    adj_codes = {int(a["scheme_code"]) for a in load_nav_adjustments()}
    has_adj = scheme_code in adj_codes

    res = analyze_historical_sip(
        dates=dates,
        adj_navs=adj_navs,
        monthly_amount=monthly_amount,
        start_date=start_dt,
        end_date=end_dt,
        valuation_date=val_dt,
        investment_day=investment_day,
        step_up_pct=step_up_pct,
        has_adjustments=has_adj,
    )
    res["scheme_name"] = info["scheme_name"]
    res["scheme_code"] = scheme_code

    # Optional reference fund comparison
    ref_code_raw = payload.get("reference_code")
    if ref_code_raw:
        try:
            ref_code = int(ref_code_raw)
            ref_info = get_scheme_info(ref_code)
            r_dates, r_navs, _ = get_nav_series(ref_code, start_date=start_dt, end_date=val_dt)
            if ref_info and len(r_dates) >= 2:
                ref_res = analyze_historical_sip(
                    dates=r_dates,
                    adj_navs=r_navs,
                    monthly_amount=monthly_amount,
                    start_date=start_dt,
                    end_date=end_dt,
                    valuation_date=val_dt,
                    investment_day=investment_day,
                    step_up_pct=step_up_pct,
                    has_adjustments=ref_code in adj_codes,
                )
                res["reference"] = {
                    "scheme_code": ref_code,
                    "scheme_name": ref_info["scheme_name"],
                    "summary": ref_res["summary"],
                    "dates": ref_res["charts"]["dates"],
                    "value": ref_res["charts"]["value"],
                }
        except (TypeError, ValueError):
            pass

    # Rolling consistency across full fund history
    all_dates, all_navs, _ = get_nav_series(scheme_code)
    win_months = max(12, res["summary"]["installments"])
    res["consistency"] = sip_rolling_consistency(
        all_dates, all_navs, monthly_amount=monthly_amount, window_months=win_months, investment_day=investment_day
    )
    return res


@sip_analysis_bp.route("/sip-analysis")
def index():
    meta = load_dataset_metadata()
    return render_template("sip_analysis.html", active_page="sip_analysis", meta=meta)


@sip_analysis_bp.route("/api/sip-analysis", methods=["POST"])
def api_sip_analysis():
    payload = request.get_json(silent=True) or {}
    try:
        return jsonify(_execute_sip_request(payload))
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400


@sip_analysis_bp.route("/api/sip-analysis/export/csv", methods=["POST"])
def api_export_csv():
    payload = request.get_json(silent=True) or {}
    try:
        res = _execute_sip_request(payload)
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400

    s = res["summary"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["NAV Research - Historical SIP Performance Export"])
    w.writerow(["Scheme", sanitize_csv_cell(f"{res['scheme_name']} ({res['scheme_code']})")])
    w.writerow(["Total Invested (INR)", s["total_invested"]])
    w.writerow(["Final Value (INR)", s["final_value"]])
    w.writerow(["Absolute Gain (INR)", s["absolute_gain"]])
    w.writerow(["Total Return (%)", s["total_return_pct"]])
    w.writerow(["XIRR (%)", s["xirr"] if s["xirr"] is not None else "N/A"])
    w.writerow([])
    w.writerow(["Installment", "Scheduled Date", "Transaction Date", "Amount (INR)", "NAV", "Units", "Cumulative Units", "Cumulative Invested", "Value (INR)", "Unrealized Gain (INR)"])
    for tx in res["transactions"]:
        w.writerow([
            tx["installment"], tx["scheduled_date"], tx["transaction_date"], tx["amount"],
            tx["nav"], tx["units"], tx["cumulative_units"], tx["cumulative_invested"],
            tx["investment_value"], tx["unrealized_gain"],
        ])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=sip_performance_report.csv"},
    )


@sip_analysis_bp.route("/api/sip-analysis/export/pdf", methods=["POST"])
def api_export_pdf():
    payload = request.get_json(silent=True) or {}
    try:
        res = _execute_sip_request(payload)
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400

    s = res["summary"]
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("NAV Research — Historical SIP Performance Report", styles["Title"]),
        Paragraph(f"Scheme: {res['scheme_name']} ({res['scheme_code']})", styles["Normal"]),
        Paragraph(
            f"Invested: INR {s['total_invested']:,.2f} | Final Value: INR {s['final_value']:,.2f} | "
            f"XIRR: {s['xirr'] if s['xirr'] is not None else 'N/A'}%",
            styles["Normal"],
        ),
        Spacer(1, 10),
    ]
    rows = [["#", "Scheduled", "Tx Date", "Amount", "NAV", "Units", "Cum. Units", "Value", "Gain/Loss"]]
    for tx in res["transactions"][:80]:
        rows.append([
            str(tx["installment"]), tx["scheduled_date"], tx["transaction_date"],
            f"{tx['amount']:,.0f}", f"{tx['nav']:.4f}", f"{tx['units']:.4f}",
            f"{tx['cumulative_units']:.4f}", f"{tx['investment_value']:,.2f}", f"{tx['unrealized_gain']:,.2f}",
        ])
    tbl = Table(rows, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#141C24")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
    ]))
    elements.append(tbl)
    doc.build(elements)
    buf.seek(0)
    return Response(
        buf.read(),
        mimetype="application/pdf",
        headers={"Content-Disposition": "attachment; filename=sip_performance_report.pdf"},
    )

