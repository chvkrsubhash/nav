"""Module 04: Individual Fund Analysis (Enriched with scheme_metadata & benchmark mapping)."""

from __future__ import annotations

from datetime import date
from flask import Blueprint, jsonify, render_template, request
import numpy as np

from analytics.drawdown import drawdown_and_recovery
from analytics.returns import (
    cagr,
    compute_annualization_factor,
    daily_returns,
    downsample_series,
    final_investment_value,
    gain_loss,
    simple_annualized_return,
    total_return,
)
from analytics.risk import annualized_volatility
from analytics.seasonality import monthly_performance_metrics
from config import CHART_MAX_POINTS, DEFAULT_INITIAL_INVESTMENT
from database.metadata_queries import get_enriched_scheme_metadata
from database.queries import get_nav_series, get_scheme_info, resolve_duration_dates
from database.schema import load_dataset_metadata

individual_bp = Blueprint("individual", __name__)


@individual_bp.route("/individual")
def index():
    meta = load_dataset_metadata()
    return render_template("individual.html", active_page="individual", meta=meta)


@individual_bp.route("/api/schemes/<int:code>/details")
def api_scheme_details(code: int):
    details = get_enriched_scheme_metadata(code)
    if not details:
        return jsonify({"error": "Scheme not found."}), 404
    return jsonify(details)


@individual_bp.route("/api/individual", methods=["POST"])
def api_individual():
    payload = request.get_json(silent=True) or {}
    try:
        code = int(payload.get("scheme_code"))
    except (TypeError, ValueError):
        return jsonify({"error": "Select a valid mutual fund scheme."}), 400

    info = get_scheme_info(code)
    if not info:
        return jsonify({"error": "Scheme not found in dataset."}), 404

    enriched = get_enriched_scheme_metadata(code) or {}
    duration = payload.get("duration", "3Y")
    custom_start = payload.get("start_date")
    custom_end = payload.get("end_date")

    meta = load_dataset_metadata()
    max_date = date.fromisoformat(meta["max_date"]) if meta.get("max_date") else None
    start_dt, end_dt = resolve_duration_dates(duration, max_date, custom_start, custom_end)

    dates, adj_navs, _ = get_nav_series(code, start_date=start_dt, end_date=end_dt)
    if len(dates) < 2:
        return jsonify({"error": "Insufficient NAV observations for the selected period."}), 400

    s_nav = float(adj_navs[0])
    e_nav = float(adj_navs[-1])
    actual_days = (dates[-1] - dates[0]).days

    fv = final_investment_value(DEFAULT_INITIAL_INVESTMENT, s_nav, e_nav)
    gl = gain_loss(fv, DEFAULT_INITIAL_INVESTMENT)
    tot_r = total_return(s_nav, e_nav)
    sar = simple_annualized_return(tot_r, actual_days)
    cagr_val = cagr(s_nav, e_nav, actual_days)

    rets = daily_returns(adj_navs)
    ann_factor = compute_annualization_factor(dates)
    ann_vol = annualized_volatility(rets, ann_factor)

    dd_info = drawdown_and_recovery(dates, adj_navs)
    monthly_info = monthly_performance_metrics(dates, adj_navs)

    arr = np.asarray(adj_navs, dtype=np.float64)
    growth_arr = DEFAULT_INITIAL_INVESTMENT * (arr / arr[0])
    ds_dates, ds_navs = downsample_series(dates, adj_navs, CHART_MAX_POINTS)
    _, ds_growth = downsample_series(dates, growth_arr, CHART_MAX_POINTS)

    return jsonify(
        {
            "info": info,
            "enriched_metadata": enriched,
            "start_date": dates[0].isoformat(),
            "end_date": dates[-1].isoformat(),
            "actual_days": actual_days,
            "metrics": {
                "initial_investment": DEFAULT_INITIAL_INVESTMENT,
                "final_value": fv,
                "gain_loss": gl,
                "total_return": tot_r,
                "simple_annualized_return": sar,
                "cagr": cagr_val,
                "ann_volatility": ann_vol,
                "max_drawdown": dd_info["max_drawdown"],
                "recovery_days": dd_info["recovery_days"],
                "recovery_status": dd_info["recovery_status"],
                "winning_months_pct": monthly_info["winning_months_pct"],
                "best_month": monthly_info["best_month"],
                "best_monthly_return": monthly_info["best_monthly_return"],
                "most_consistent_month": monthly_info["most_consistent_month"],
                "consistent_month_win_rate": monthly_info["consistent_month_win_rate"],
                "total_valid_months": monthly_info["total_valid_months"],
            },
            "nav_chart": {"dates": ds_dates, "values": ds_navs},
            "growth_chart": {"dates": ds_dates, "values": ds_growth},
        }
    )
