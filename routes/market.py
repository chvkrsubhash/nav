"""Module 06: Market & Category Overview (Active Universe + Validated Indian PRI Indices)."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from analytics.market_overview import compute_market_overview
from database.metadata_queries import list_validated_indices
from database.schema import load_dataset_metadata, load_reference_funds
from services.market_analytics import compute_validated_indices_overview

market_bp = Blueprint("market", __name__)


@market_bp.route("/market")
def index():
    meta = load_dataset_metadata()
    ref_map = load_reference_funds()
    indices = list_validated_indices()
    return render_template("market.html", active_page="market", meta=meta, ref_map=ref_map, indices=indices)


@market_bp.route("/api/market")
def api_market():
    fund_type = request.args.get("fund_type", "ALL")
    category = request.args.get("category", "ALL")
    duration = request.args.get("duration", "1Y")
    year_str = request.args.get("year", "")
    try:
        selected_year = int(year_str) if year_str else None
    except ValueError:
        selected_year = None

    data = compute_market_overview(
        fund_type=fund_type,
        category=category,
        duration_col=duration,
        selected_year=selected_year,
    )
    data["validated_indices"] = compute_validated_indices_overview(duration=duration)
    return jsonify(data)
