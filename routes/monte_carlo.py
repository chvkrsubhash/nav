"""Module 11 (Advanced): Monte Carlo Investment Simulation."""

from __future__ import annotations

from datetime import date
from flask import Blueprint, Response, jsonify, render_template, request

from analytics.monte_carlo import run_monte_carlo
from database.queries import get_nav_series, get_scheme_info
from database.schema import load_dataset_metadata
from reports.pdf_generator import build_analytics_pdf

monte_carlo_bp = Blueprint("monte_carlo", __name__)


@monte_carlo_bp.route("/monte-carlo")
def index():
    meta = load_dataset_metadata()
    return render_template("monte_carlo.html", active_page="monte_carlo", meta=meta)


@monte_carlo_bp.route("/api/monte-carlo", methods=["POST"])
def api_monte_carlo():
    payload = request.get_json(silent=True) or {}
    try:
        code = int(payload.get("scheme_code"))
    except (TypeError, ValueError):
        return jsonify({"error": "Select a valid mutual fund scheme."}), 400

    info = get_scheme_info(code)
    if not info:
        return jsonify({"error": "Scheme not found in dataset."}), 404

    start_dt = date.fromisoformat(payload["start_date"]) if payload.get("start_date") else None
    end_dt = date.fromisoformat(payload["end_date"]) if payload.get("end_date") else None
    dates, adj_navs, _ = get_nav_series(code, start_date=start_dt, end_date=end_dt)

    try:
        init_inv = float(payload.get("initial_investment", 100000))
        monthly_inv = float(payload.get("monthly_investment", 0) or 0)
        years = int(payload.get("years", 10))
        num_paths = int(payload.get("num_paths", 1000))
        method = payload.get("method", "gbm")
        target_val = float(payload["target_value"]) if payload.get("target_value") else None
        seed = int(payload["seed"]) if payload.get("seed") not in (None, "") else None

        res = run_monte_carlo(
            dates=dates,
            adj_navs=adj_navs,
            initial_investment=init_inv,
            monthly_investment=monthly_inv,
            years=years,
            num_paths=num_paths,
            method=method,
            target_value=target_val,
            seed=seed,
        )
        res["scheme_name"] = info["scheme_name"]
        res["scheme_code"] = code
        return jsonify(res)
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400


@monte_carlo_bp.route("/api/monte-carlo/export/pdf", methods=["POST"])
def api_monte_carlo_pdf():
    """Export exact displayed Monte Carlo results without rerunning the simulation."""
    data = request.get_json(silent=True) or {}
    s = data.get("summary")
    if not s:
        return jsonify({"error": "No displayed simulation results provided."}), 400

    charts = [
        (str(c[0])[:100], str(c[1]))
        for c in (data.get("charts") or [])
        if len(c) >= 2
    ][:5]
    pdf_bytes = build_analytics_pdf(
        title="Monte Carlo Investment Simulation",
        subtitle=f"Scheme: {data.get('scheme_name', 'Selected Fund')} ({data.get('scheme_code', '')})",
        parameters=[
            ("Methodology", str(s.get("method", "")).upper()),
            ("Simulation Paths", f"{s.get('num_paths', '')}"),
            ("Duration", f"{s.get('years', '')} Years"),
            ("Calibration Period", f"{s.get('calibration_start', '')} to {s.get('calibration_end', '')}"),
            ("Random Seed", str(s.get("seed") if s.get("seed") is not None else "Not fixed")),
        ],
        summary_metrics=[
            ("Total Invested", f"INR {s.get('total_invested', 0):,.2f}"),
            ("Estimated Drift (mu)", f"{s.get('estimated_drift_pct', 0)}%"),
            ("Estimated Volatility (sigma)", f"{s.get('estimated_volatility_pct', 0)}%"),
            ("Mean Final Value", f"INR {s.get('mean_final_value', 0):,.2f}"),
            ("Median Final Value (50th)", f"INR {s.get('median_final_value', 0):,.2f}"),
            ("5th / 95th Percentile", f"INR {s.get('p5_final_value', 0):,.2f} / INR {s.get('p95_final_value', 0):,.2f}"),
            ("Simulated Loss Frequency", f"{s.get('loss_frequency_pct', 0)}%"),
        ],
        table_headers=["Percentile", "Simulated Final Value (INR)"],
        table_rows=[
            ["5th Percentile", f"{s.get('p5_final_value', 0):,.2f}"],
            ["25th Percentile", f"{s.get('p25_final_value', 0):,.2f}"],
            ["50th Percentile (Median)", f"{s.get('median_final_value', 0):,.2f}"],
            ["75th Percentile", f"{s.get('p75_final_value', 0):,.2f}"],
            ["95th Percentile", f"{s.get('p95_final_value', 0):,.2f}"],
        ],
        charts=charts,
        notes=[
            "Monte Carlo simulation results are hypothetical and depend on historical data, statistical assumptions and the selected model.",
            "All probabilities are model-dependent simulated frequencies, not predictions or guarantees.",
        ],
    )
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": "attachment; filename=monte_carlo_report.pdf"},
    )

