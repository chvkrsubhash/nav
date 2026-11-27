"""Module 09 (Advanced): Fund Correlation Matrix."""

from __future__ import annotations

from datetime import date
from flask import Blueprint, jsonify, render_template, request

from analytics.correlation import analyze_fund_correlation
from config import MAX_COMPARISON_FUNDS
from database.queries import get_nav_series, get_scheme_info, resolve_duration_dates
from database.schema import load_dataset_metadata

correlation_bp = Blueprint("correlation", __name__)


@correlation_bp.route("/correlation")
def index():
    meta = load_dataset_metadata()
    return render_template("correlation.html", active_page="correlation", meta=meta)


@correlation_bp.route("/api/correlation", methods=["POST"])
def api_correlation():
    payload = request.get_json(silent=True) or {}
    raw_codes = payload.get("scheme_codes") or []
    ref_code = payload.get("reference_code")
    frequency = payload.get("frequency", "daily")
    method = payload.get("method", "pearson")
    duration = payload.get("duration", "3Y")
    custom_start = payload.get("start_date")
    custom_end = payload.get("end_date")
    pair_a = int(payload.get("pair_a", 0))
    pair_b = int(payload.get("pair_b", 1))

    codes: list[tuple[int, bool]] = []
    seen = set()
    for c in raw_codes:
        try:
            ci = int(c)
            if ci not in seen:
                codes.append((ci, False))
                seen.add(ci)
        except (TypeError, ValueError):
            continue

    if len(codes) < 2 or len(codes) > MAX_COMPARISON_FUNDS:
        return jsonify({"error": f"Select between 2 and {MAX_COMPARISON_FUNDS} mutual fund schemes."}), 400

    if ref_code is not None and str(ref_code).strip() != "":
        try:
            rc = int(ref_code)
            if rc not in seen:
                codes.append((rc, True))
        except (TypeError, ValueError):
            pass

    meta = load_dataset_metadata()
    max_date = date.fromisoformat(meta["max_date"]) if meta.get("max_date") else None
    start_dt, end_dt = resolve_duration_dates(duration, max_date, custom_start, custom_end)

    schemes = []
    for code, is_ref in codes:
        info = get_scheme_info(code)
        if not info:
            return jsonify({"error": f"Scheme {code} not found."}), 404
        dates, adj_navs, _ = get_nav_series(code, start_date=start_dt, end_date=end_dt)
        if len(dates) < 2:
            return jsonify({"error": f"Insufficient NAV observations for {info['scheme_name']}."}), 400
        schemes.append({
            "scheme_code": code,
            "scheme_name": f"{info['scheme_name']} (Ref)" if is_ref else info["scheme_name"],
            "dates": dates,
            "adj_navs": adj_navs,
            "is_reference": is_ref,
        })

    try:
        res = analyze_fund_correlation(
            schemes=schemes,
            frequency=frequency,
            method=method,
            pair_indices=(pair_a, pair_b),
        )
        return jsonify(res)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

