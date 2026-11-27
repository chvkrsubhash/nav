"""Module 10 (Advanced): Monthly Seasonality Analysis."""

from __future__ import annotations

from datetime import date
from flask import Blueprint, jsonify, render_template, request

from analytics.monthly_seasonality import analyze_monthly_seasonality
from database.queries import get_nav_series, get_scheme_info, resolve_duration_dates
from database.schema import load_dataset_metadata

monthly_seasonality_bp = Blueprint("monthly_seasonality", __name__)


@monthly_seasonality_bp.route("/monthly-seasonality")
def index():
    meta = load_dataset_metadata()
    return render_template("monthly_seasonality.html", active_page="monthly_seasonality", meta=meta)


@monthly_seasonality_bp.route("/api/monthly-seasonality", methods=["POST"])
def api_monthly_seasonality():
    payload = request.get_json(silent=True) or {}
    try:
        code = int(payload.get("scheme_code"))
    except (TypeError, ValueError):
        return jsonify({"error": "Select a valid mutual fund scheme."}), 400

    info = get_scheme_info(code)
    if not info:
        return jsonify({"error": "Scheme not found in dataset."}), 404

    duration = payload.get("duration", "ALL")
    custom_start = payload.get("start_date")
    custom_end = payload.get("end_date")
    start_year = int(payload["start_year"]) if payload.get("start_year") else None
    end_year = int(payload["end_year"]) if payload.get("end_year") else None

    meta = load_dataset_metadata()
    max_date = date.fromisoformat(meta["max_date"]) if meta.get("max_date") else None
    start_dt, end_dt = resolve_duration_dates(duration, max_date, custom_start, custom_end)

    dates, adj_navs, _ = get_nav_series(code, start_date=start_dt, end_date=end_dt)
    if len(dates) < 2:
        return jsonify({"error": "Insufficient NAV observations for the selected period."}), 400

    ref_dates, ref_navs, ref_name = None, None, None
    if payload.get("reference_code"):
        try:
            rc = int(payload["reference_code"])
            r_info = get_scheme_info(rc)
            if r_info:
                ref_dates, ref_navs, _ = get_nav_series(rc, start_date=start_dt, end_date=end_dt)
                ref_name = r_info["scheme_name"]
        except (TypeError, ValueError):
            pass

    try:
        res = analyze_monthly_seasonality(
            dates=dates,
            adj_navs=adj_navs,
            start_year=start_year,
            end_year=end_year,
            ref_dates=ref_dates,
            ref_navs=ref_navs,
            ref_name=ref_name,
        )
        res["scheme_name"] = info["scheme_name"]
        res["scheme_code"] = code
        return jsonify(res)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

