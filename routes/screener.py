"""Module 05: Fund Explorer & Screener."""

from __future__ import annotations

from flask import Blueprint, Response, jsonify, render_template, request

from analytics.screener import export_screener_csv
from config import SCREENER_PAGE_SIZE
from database.queries import get_screener_schemes
from database.schema import load_dataset_metadata, load_reference_funds

screener_bp = Blueprint("screener", __name__)


def _parse_float(val: str | None) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except ValueError:
        return None


def _parse_screener_filters(args) -> dict:
    # Percentage inputs from UI are converted to decimals for return/vol/mdd columns
    def pct_to_dec(v):
        f = _parse_float(v)
        return (f / 100.0) if f is not None else None

    return {
        "q": args.get("q", "").strip(),
        "fund_house": args.get("fund_house", "").strip() or None,
        "plan_type": args.get("plan_type", "").strip() or None,
        "investment_option": args.get("investment_option", "").strip() or None,
        "ref_category": args.get("ref_category", "").strip() or None,
        "min_history": _parse_float(args.get("min_history")),
        "min_nav": _parse_float(args.get("min_nav")),
        "max_nav": _parse_float(args.get("max_nav")),
        "min_ret_1y": pct_to_dec(args.get("min_ret_1y")),
        "max_ret_1y": pct_to_dec(args.get("max_ret_1y")),
        "min_cagr_3y": pct_to_dec(args.get("min_cagr_3y")),
        "max_cagr_3y": pct_to_dec(args.get("max_cagr_3y")),
        "min_vol": pct_to_dec(args.get("min_vol")),
        "max_vol": pct_to_dec(args.get("max_vol")),
        "min_mdd": pct_to_dec(args.get("min_mdd")),
        "max_mdd": pct_to_dec(args.get("max_mdd")),
        "exclude_stale": args.get("exclude_stale", "false").lower() == "true",
    }


@screener_bp.route("/screener")
def index():
    meta = load_dataset_metadata()
    ref_map = load_reference_funds()
    categories = sorted({cat for cats in ref_map.values() for cat in cats.keys()})
    return render_template("screener.html", active_page="screener", meta=meta, categories=categories)


@screener_bp.route("/api/screener")
def api_screener():
    filters = _parse_screener_filters(request.args)
    sort_by = request.args.get("sort_by", "ret_1y")
    sort_dir = request.args.get("sort_dir", "desc")
    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    data = get_screener_schemes(
        filters=filters,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=SCREENER_PAGE_SIZE,
    )
    data["page"] = page
    data["page_size"] = SCREENER_PAGE_SIZE
    return jsonify(data)


@screener_bp.route("/api/screener/export.csv")
def api_screener_export():
    filters = _parse_screener_filters(request.args)
    sort_by = request.args.get("sort_by", "ret_1y")
    sort_dir = request.args.get("sort_dir", "desc")
    data = get_screener_schemes(
        filters=filters,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=1,
        page_size=2000,
    )
    csv_text = export_screener_csv(data["rows"])
    return Response(
        csv_text,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=mutual_fund_screener.csv"},
    )

