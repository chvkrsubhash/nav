"""Module 01: Compare Mutual Funds."""

from __future__ import annotations

from datetime import date
from flask import Blueprint, Response, jsonify, render_template, request
import numpy as np

from analytics.drawdown import drawdown_and_recovery
from analytics.returns import (
    cagr,
    compute_annualization_factor,
    daily_returns,
    downsample_series,
    final_investment_value,
    gain_loss,
    total_return,
)
from analytics.risk import annualized_volatility, sharpe_ratio, sortino_ratio
from config import CHART_MAX_POINTS, DEFAULT_INITIAL_INVESTMENT, MAX_COMPARISON_FUNDS
from database.metadata_queries import (
    get_enriched_scheme_metadata,
    get_index_series,
    list_validated_indices,
)
from database.queries import (
    get_multi_nav_series,
    get_scheme_info,
    resolve_duration_dates,
    search_schemes,
)
from database.schema import load_dataset_metadata
from reports.pdf_generator import build_analytics_pdf

comparison_bp = Blueprint("comparison", __name__)


@comparison_bp.route("/")
@comparison_bp.route("/compare")
def index():
    meta = load_dataset_metadata()
    indices = list_validated_indices()
    return render_template("comparison.html", active_page="compare", meta=meta, indices=indices)


@comparison_bp.route("/api/schemes/search")
def api_search_schemes():
    q = request.args.get("q", "")
    limit = min(int(request.args.get("limit", 30)), 100)
    return jsonify({"results": search_schemes(q, limit=limit)})


@comparison_bp.route("/api/compare", methods=["POST"])
def api_compare():
    payload = request.get_json(silent=True) or {}
    raw_codes = payload.get("scheme_codes") or []
    ref_code = payload.get("reference_code")
    duration = payload.get("duration", "1Y")
    custom_start = payload.get("start_date")
    custom_end = payload.get("end_date")

    try:
        scheme_codes = []
        for c in raw_codes:
            ic = int(c)
            if ic not in scheme_codes:
                scheme_codes.append(ic)
        if len(scheme_codes) > MAX_COMPARISON_FUNDS:
            return jsonify({"error": f"Maximum {MAX_COMPARISON_FUNDS} schemes allowed."}), 400
        ref_int = int(ref_code) if ref_code else None
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid scheme code format."}), 400

    if not scheme_codes:
        return jsonify({"error": "Select at least one mutual fund scheme."}), 400

    all_codes = list(scheme_codes)
    if ref_int and ref_int not in all_codes:
        all_codes.append(ref_int)

    meta = load_dataset_metadata()
    max_date = date.fromisoformat(meta["max_date"]) if meta.get("max_date") else None
    start_dt, end_dt = resolve_duration_dates(duration, max_date, custom_start, custom_end)

    series_map = get_multi_nav_series(all_codes, start_date=start_dt, end_date=end_dt)
    infos = {c: get_scheme_info(c) for c in all_codes}

    # Check non-empty series
    valid_codes = [c for c in all_codes if len(series_map.get(c, ([], []))[0]) >= 2]
    if not valid_codes:
        return jsonify({"error": "No overlapping NAV observations found for the selected period."}), 404

    # Common valid dates for normalized ₹10,000 growth
    date_sets = [set(series_map[c][0]) for c in valid_codes]
    common_dates = sorted(set.intersection(*date_sets)) if date_sets else []

    nav_chart = []
    growth_chart = []
    table_rows = []

    for c in valid_codes:
        info = infos.get(c) or {"scheme_code": c, "scheme_name": f"Scheme {c}"}
        is_ref = (c == ref_int)
        dates, navs = series_map[c]

        ds_dates, ds_navs = downsample_series(dates, navs, CHART_MAX_POINTS)
        nav_chart.append(
            {
                "scheme_code": c,
                "name": f"{info['scheme_name']} (Reference)" if is_ref else info["scheme_name"],
                "is_reference": is_ref,
                "dates": ds_dates,
                "values": ds_navs,
            }
        )

        if len(common_dates) >= 2:
            lookup = dict(zip(dates, navs))
            common_navs = np.array([lookup[d] for d in common_dates], dtype=np.float64)
            s_nav = float(common_navs[0])
            e_nav = float(common_navs[-1])
            actual_days = (common_dates[-1] - common_dates[0]).days
            norm_vals = DEFAULT_INITIAL_INVESTMENT * (common_navs / s_nav)
            g_dates, g_vals = downsample_series(common_dates, norm_vals, CHART_MAX_POINTS)
            growth_chart.append(
                {
                    "scheme_code": c,
                    "name": f"{info['scheme_name']} (Reference)" if is_ref else info["scheme_name"],
                    "is_reference": is_ref,
                    "dates": g_dates,
                    "values": g_vals,
                }
            )
            fv = final_investment_value(DEFAULT_INITIAL_INVESTMENT, s_nav, e_nav)
            gl = gain_loss(fv, DEFAULT_INITIAL_INVESTMENT)
            tot_r = total_return(s_nav, e_nav)
            cagr_v = cagr(s_nav, e_nav, actual_days)
        else:
            s_nav = float(navs[0])
            e_nav = float(navs[-1])
            actual_days = (dates[-1] - dates[0]).days
            fv = final_investment_value(DEFAULT_INITIAL_INVESTMENT, s_nav, e_nav)
            gl = gain_loss(fv, DEFAULT_INITIAL_INVESTMENT)
            tot_r = total_return(s_nav, e_nav)
            cagr_v = cagr(s_nav, e_nav, actual_days)

        cov_str = (
            f"{info.get('first_nav_date', '')} to {info.get('latest_nav_date', '')} "
            f"({info.get('history_years', 0):.1f} yrs)"
        )
        enr = get_enriched_scheme_metadata(c) or {}
        if len(common_dates) >= 2:
            lookup = dict(zip(dates, navs))
            c_navs = np.array([lookup[d] for d in common_dates], dtype=np.float64)
            c_dates = common_dates
        else:
            c_navs = np.array(navs, dtype=np.float64)
            c_dates = dates
        rets = daily_returns(c_navs)
        ann_f = compute_annualization_factor(c_dates)
        vol = annualized_volatility(rets, ann_f)
        sh = sharpe_ratio(rets, ann_f)
        so = sortino_ratio(rets, ann_f)
        dd = drawdown_and_recovery(c_dates, c_navs)
        ter_val = enr.get("ter_direct") if "direct" in str(enr.get("plan_type", "")).lower() else enr.get("ter_regular")
        table_rows.append(
            {
                "scheme_code": c,
                "scheme_name": info["scheme_name"],
                "is_reference": is_ref,
                "start_nav": round(s_nav, 4),
                "end_nav": round(e_nav, 4),
                "initial_investment": DEFAULT_INITIAL_INVESTMENT,
                "final_value": round(fv, 2) if fv is not None else None,
                "gain_loss": round(gl, 2) if gl is not None else None,
                "total_return": tot_r,
                "cagr": cagr_v,
                "ann_volatility": vol,
                "max_drawdown": dd["max_drawdown"],
                "sharpe": sh,
                "sortino": so,
                "aum_cr": enr.get("aum_cr"),
                "ter": ter_val,
                "riskometer": enr.get("riskometer"),
                "category": enr.get("category_sub"),
                "plan_type": enr.get("plan_type") or info.get("plan_type"),
                "declared_benchmark": enr.get("declared_benchmark"),
                "fund_age_years": info.get("history_years"),
                "coverage": cov_str,
            }
        )

    # Optional validated Indian PRI index overlay
    index_id = payload.get("index_id")
    pri_warning = False
    if index_id:
        idx_dates, idx_vals, idx_meta = get_index_series(str(index_id), start_date=start_dt, end_date=end_dt)
        if len(idx_dates) >= 2 and idx_meta:
            pri_warning = True
            idx_base = idx_vals[0]
            norm_idx = [DEFAULT_INITIAL_INVESTMENT * (v / idx_base) for v in idx_vals]
            ds_id, ds_iv = downsample_series(idx_dates, norm_idx, CHART_MAX_POINTS)
            growth_chart.append(
                {
                    "scheme_code": index_id,
                    "name": f"{idx_meta['index_name']} (PRI)",
                    "is_reference": True,
                    "dates": ds_id,
                    "values": ds_iv,
                }
            )

    return jsonify(
        {
            "common_start_date": common_dates[0].isoformat() if common_dates else None,
            "common_end_date": common_dates[-1].isoformat() if common_dates else None,
            "pri_warning": pri_warning,
            "nav_chart": nav_chart,
            "growth_chart": growth_chart,
            "table": table_rows,
        }
    )


@comparison_bp.route("/api/compare/export/pdf", methods=["POST"])
def api_compare_pdf():
    """Export displayed comparison summary table to PDF."""
    data = request.get_json(silent=True) or {}
    rows = data.get("table") or []
    if not rows:
        return jsonify({"error": "No comparison results to export."}), 400
    pdf_rows = [
        [
            r.get("scheme_name", "")[:34],
            r.get("plan_type", "—"),
            r.get("category") or "—",
            f"{r['total_return']*100:.2f}%" if r.get("total_return") is not None else "N/A",
            f"{r['cagr']*100:.2f}%" if r.get("cagr") is not None else "N/A",
            f"{r['ann_volatility']*100:.2f}%" if r.get("ann_volatility") is not None else "N/A",
            f"{r['max_drawdown']*100:.2f}%" if r.get("max_drawdown") is not None else "N/A",
            f"{r['sharpe']:.2f}" if r.get("sharpe") is not None else "N/A",
            f"{r['aum_cr']:.0f}" if r.get("aum_cr") is not None else "—",
            f"{r['ter']:.2f}%" if r.get("ter") is not None else "—",
        ]
        for r in rows
    ]
    pdf_bytes = build_analytics_pdf(
        title="Mutual Fund Comparison Report",
        subtitle=f"Common Period: {data.get('common_start_date', '—')} to {data.get('common_end_date', '—')}",
        parameters=[("Schemes Compared", str(len(rows)))],
        summary_metrics=[],
        table_headers=["Scheme", "Plan", "Category", "Total Ret", "CAGR", "Vol", "MDD", "Sharpe", "AUM(Cr)", "TER"],
        table_rows=pdf_rows,
        pri_warning=bool(data.get("pri_warning")),
    )
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": "attachment; filename=comparison_report.pdf"},
    )

