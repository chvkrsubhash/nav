"""Module 07: Market Cycle Analysis."""

from __future__ import annotations

from datetime import date
from flask import Blueprint, jsonify, render_template, request
import numpy as np

from analytics.market_cycles import analyze_market_cycles
from analytics.returns import downsample_series
from config import CHART_MAX_POINTS, DEFAULT_INITIAL_INVESTMENT
from database.queries import (
    get_nav_series,
    get_scheme_info,
    get_validated_reference_funds,
    resolve_duration_dates,
)
from database.schema import load_dataset_metadata

market_cycles_bp = Blueprint("market_cycles", __name__)


@market_cycles_bp.route("/market-cycles")
def index():
    meta = load_dataset_metadata()
    ref_funds = get_validated_reference_funds()
    return render_template("market_cycles.html", active_page="market_cycles", meta=meta, ref_funds=ref_funds)


@market_cycles_bp.route("/api/market-cycles", methods=["POST"])
def api_market_cycles():
    payload = request.get_json(silent=True) or {}
    try:
        ref_code = int(payload.get("ref_code"))
    except (TypeError, ValueError):
        return jsonify({"error": "Select a valid reference fund category."}), 400

    duration = payload.get("duration", "ALL")
    custom_start = payload.get("start_date")
    custom_end = payload.get("end_date")

    info = get_scheme_info(ref_code)
    if not info:
        return jsonify({"error": "Reference fund not found in dataset."}), 404

    meta = load_dataset_metadata()
    max_date = date.fromisoformat(meta["max_date"]) if meta.get("max_date") else None
    start_dt, end_dt = resolve_duration_dates(duration, max_date, custom_start, custom_end)

    dates, adj_navs, _ = get_nav_series(ref_code, start_date=start_dt, end_date=end_dt)
    if len(dates) < 2:
        return jsonify({"error": "Insufficient observations for market cycle analysis."}), 400

    analysis = analyze_market_cycles(dates, adj_navs)

    arr = np.asarray(adj_navs, dtype=np.float64)
    growth_arr = DEFAULT_INITIAL_INVESTMENT * (arr / arr[0])
    ds_dates, ds_navs = downsample_series(dates, adj_navs, CHART_MAX_POINTS)
    _, ds_growth = downsample_series(dates, growth_arr, CHART_MAX_POINTS)
    uw_dates, uw_vals = downsample_series(
        analysis["underwater_dates"],
        [v * 100.0 for v in analysis["underwater_values"]],
        CHART_MAX_POINTS,
    )

    return jsonify(
        {
            "info": info,
            "start_date": dates[0].isoformat(),
            "end_date": dates[-1].isoformat(),
            "summary": analysis["summary"],
            "cycles": analysis["cycles"],
            "phases": analysis["phases"],
            "nav_chart": {"dates": ds_dates, "values": ds_navs},
            "growth_chart": {"dates": ds_dates, "values": ds_growth},
            "underwater_chart": {"dates": uw_dates, "values": uw_vals},
        }
    )

