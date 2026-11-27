"""Module 03: Category Performance Heatmap (Actual Category Aggregation & Reference Mode)."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from analytics.heatmap import compute_category_heatmap
from database.metadata_queries import list_actual_categories, list_validated_indices
from database.schema import load_dataset_metadata, load_reference_funds
from services.market_analytics import compute_actual_category_heatmap, compute_index_heatmap

heatmap_bp = Blueprint("heatmap", __name__)


@heatmap_bp.route("/heatmap")
def index():
    meta = load_dataset_metadata()
    ref_map = load_reference_funds()
    actual_cats = list_actual_categories("Direct")
    indices = list_validated_indices()
    return render_template("heatmap.html", active_page="heatmap", meta=meta, ref_map=ref_map, actual_cats=actual_cats, indices=indices)


@heatmap_bp.route("/api/heatmap", methods=["POST"])
def api_heatmap():
    payload = request.get_json(silent=True) or {}
    mode = payload.get("mode", "reference")
    start_year = payload.get("start_year")
    end_year = payload.get("end_year")
    try:
        sy = int(start_year) if start_year else None
        ey = int(end_year) if end_year else None
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid year filter."}), 400

    if mode == "indices_pri":
        return jsonify(compute_index_heatmap(
            index_group=payload.get("category_group") or payload.get("fund_type", "ALL"),
            selected_indices=payload.get("categories") or None,
            start_year=sy,
            end_year=ey,
        ))

    if mode == "actual_category":
        data = compute_actual_category_heatmap(
            plan_mode=payload.get("plan_mode", "Direct"),
            metric=payload.get("metric", "equal_weighted"),
            category_group=payload.get("category_group") or payload.get("fund_type", "ALL"),
            selected_categories=payload.get("categories") or None,
            start_year=sy,
            end_year=ey,
        )
        return jsonify(data)

    fund_type = payload.get("fund_type", "ALL")
    categories = payload.get("categories") or None
    data = compute_category_heatmap(
        fund_type=fund_type,
        selected_categories=categories,
        start_year=sy,
        end_year=ey,
    )
    data["mode"] = "reference"
    return jsonify(data)
