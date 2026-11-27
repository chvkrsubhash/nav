"""Module 02: Peer Fund Analysis."""

from __future__ import annotations

from datetime import date
from flask import Blueprint, jsonify, render_template, request

from analytics.peer_analysis import compute_peer_analysis
from database.queries import (
    get_multi_nav_series,
    get_scheme_info,
    get_validated_reference_funds,
    resolve_duration_dates,
)
from database.schema import load_dataset_metadata

peer_bp = Blueprint("peer", __name__)


@peer_bp.route("/peer")
def index():
    meta = load_dataset_metadata()
    ref_funds = get_validated_reference_funds()
    return render_template("peer.html", active_page="peer", meta=meta, ref_funds=ref_funds)


@peer_bp.route("/api/reference-funds")
def api_reference_funds():
    return jsonify({"reference_funds": get_validated_reference_funds()})


@peer_bp.route("/api/peer", methods=["POST"])
def api_peer():
    payload = request.get_json(silent=True) or {}
    try:
        f1 = int(payload.get("fund1"))
        f2 = int(payload.get("fund2"))
        ref = int(payload.get("ref_code"))
    except (TypeError, ValueError):
        return jsonify({"error": "Please select Fund 1, Fund 2, and a Reference Fund."}), 400

    duration = payload.get("duration", "3Y")
    custom_start = payload.get("start_date")
    custom_end = payload.get("end_date")

    info1 = get_scheme_info(f1)
    info2 = get_scheme_info(f2)
    info_ref = get_scheme_info(ref)
    if not info1 or not info2 or not info_ref:
        return jsonify({"error": "One or more selected scheme codes were not found in the dataset."}), 404

    meta = load_dataset_metadata()
    max_date = date.fromisoformat(meta["max_date"]) if meta.get("max_date") else None
    latest_yr = max_date.year if max_date else None
    start_dt, end_dt = resolve_duration_dates(duration, max_date, custom_start, custom_end)

    codes = list({f1, f2, ref})
    windowed = get_multi_nav_series(codes, start_date=start_dt, end_date=end_dt)
    full = get_multi_nav_series(codes)

    result = compute_peer_analysis(info1, info2, info_ref, windowed, full, latest_dataset_year=latest_yr)
    if "error" in result:
        return jsonify(result), 400
    return jsonify(result)

