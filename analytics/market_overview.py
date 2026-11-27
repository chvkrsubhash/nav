"""Market & Category Overview analytics using precomputed scheme summaries and reference funds."""

from __future__ import annotations

from typing import Any, Optional
import numpy as np

from analytics.returns import calendar_year_returns
from analytics.seasonality import monthly_performance_metrics
from config import SCHEME_SUMMARY_PARQUET_PATH
from database.connection import get_connection, is_database_ready
from database.queries import get_multi_nav_series
from database.schema import load_dataset_metadata, load_reference_funds


def compute_market_overview(
    fund_type: Optional[str] = None,
    category: Optional[str] = None,
    duration_col: str = "ret_1y",
    selected_year: Optional[int] = None,
) -> dict[str, Any]:
    """Compute broad scheme universe statistics and reference category visualizations."""
    if not is_database_ready():
        return {"available": False}

    valid_dur_cols = {
        "1M": "ret_1m",
        "3M": "ret_3m",
        "6M": "ret_6m",
        "1Y": "ret_1y",
        "3Y": "cagr_3y",
        "5Y": "cagr_5y",
        "10Y": "cagr_10y",
    }
    col = valid_dur_cols.get(duration_col.upper(), "ret_1y") if duration_col else "ret_1y"
    summary_path = str(SCHEME_SUMMARY_PARQUET_PATH).replace("\\", "/")

    # Filter eligible active schemes (Growth preferred or all non-stale schemes with valid metric)
    clauses = [f"{col} IS NOT NULL", "is_stale = FALSE"]
    params: list[Any] = []
    if fund_type and fund_type != "ALL":
        clauses.append("reference_type = ?")
        params.append(fund_type)
    if category and category != "ALL":
        clauses.append("reference_category = ?")
        params.append(category)

    where_sql = " AND ".join(clauses)
    with get_connection(read_only=True) as conn:
        vals = [
            float(r[0]) * 100.0
            for r in conn.execute(
                f"SELECT {col} FROM read_parquet('{summary_path}') WHERE {where_sql}",
                params,
            ).fetchall()
        ]
        # Fallback if filtering by reference_type/category yields only 1 scheme -> also fetch overall active universe
        all_active_vals = [
            float(r[0]) * 100.0
            for r in conn.execute(
                f"SELECT {col} FROM read_parquet('{summary_path}') WHERE {col} IS NOT NULL AND is_stale = FALSE"
            ).fetchall()
        ]

    target_vals = vals if vals else all_active_vals
    arr = np.array(target_vals, dtype=np.float64) if target_vals else np.array([], dtype=np.float64)

    if arr.size > 0:
        pos_cnt = int(np.sum(arr > 0))
        neg_cnt = int(np.sum(arr < 0))
        unch_cnt = int(np.sum(arr == 0))
        kpis = {
            "eligible_schemes": int(arr.size),
            "positive_schemes": pos_cnt,
            "negative_schemes": neg_cnt,
            "unchanged_schemes": unch_cnt,
            "positive_pct": round((pos_cnt / arr.size) * 100.0, 2),
            "avg_return": round(float(np.mean(arr)), 2),
            "median_return": round(float(np.median(arr)), 2),
            "highest_return": round(float(np.max(arr)), 2),
            "lowest_return": round(float(np.min(arr)), 2),
        }
        # Histogram bins for distribution
        hist_counts, hist_edges = np.histogram(np.clip(arr, -50, 100), bins=15)
        dist_hist = {
            "bins": [f"{hist_edges[i]:.0f}% to {hist_edges[i+1]:.0f}%" for i in range(len(hist_counts))],
            "counts": [int(c) for c in hist_counts],
        }
    else:
        kpis = {
            "eligible_schemes": 0,
            "positive_schemes": 0,
            "negative_schemes": 0,
            "unchanged_schemes": 0,
            "positive_pct": 0.0,
            "avg_return": None,
            "median_return": None,
            "highest_return": None,
            "lowest_return": None,
        }
        dist_hist = {"bins": [], "counts": []}

    # Reference category performance bar chart, ranking, and risk-return scatter
    ref_map = load_reference_funds()
    ref_codes = []
    code_meta = {}
    for ft, cats in ref_map.items():
        if fund_type and fund_type != "ALL" and ft != fund_type:
            continue
        for cat_name, c in cats.items():
            ref_codes.append(int(c))
            code_meta[int(c)] = (ft, cat_name)

    ref_bars = []
    if ref_codes:
        placeholders = ",".join(["?"] * len(ref_codes))
        with get_connection(read_only=True) as conn:
            r_rows = conn.execute(
                f"""
                SELECT scheme_code, {col}, ann_volatility, cagr_3y
                FROM read_parquet('{summary_path}')
                WHERE scheme_code IN ({placeholders})
                """,
                ref_codes,
            ).fetchall()
        for sc, metric_val, vol, c3 in r_rows:
            if metric_val is not None:
                ft, cat_name = code_meta[int(sc)]
                ref_bars.append(
                    {
                        "category": f"{cat_name} ({ft})",
                        "return_pct": round(float(metric_val) * 100.0, 2),
                        "volatility_pct": round(float(vol) * 100.0, 2) if vol is not None else None,
                        "cagr_3y_pct": round(float(c3) * 100.0, 2) if c3 is not None else None,
                    }
                )
    ref_bars.sort(key=lambda x: x["return_pct"], reverse=True)

    # Monthly & Annual trend for selected reference category (or Nifty 50 proxy 101314)
    meta = load_dataset_metadata()
    latest_yr = int(meta["max_date"][:4]) if meta.get("max_date") else None
    proxy_code = None
    if fund_type and category and fund_type in ref_map and category in ref_map[fund_type]:
        proxy_code = ref_map[fund_type][category]
    elif ref_codes:
        proxy_code = 101314 if 101314 in ref_codes else ref_codes[0]

    monthly_trend = []
    annual_trend = []
    if proxy_code:
        s_map = get_multi_nav_series([proxy_code])
        p_dates, p_navs = s_map.get(proxy_code, ([], []))
        if p_dates:
            m_stats = monthly_performance_metrics(p_dates, p_navs)
            m_series = m_stats.get("monthly_series", [])
            if selected_year:
                m_series = [m for m in m_series if m["year"] == selected_year]
            else:
                m_series = m_series[-24:]
            monthly_trend = [
                {"label": m["label"], "return_pct": round(m["return"] * 100.0, 2)}
                for m in m_series
            ]
            cy = calendar_year_returns(p_dates, p_navs, latest_dataset_year=latest_yr)
            annual_trend = [
                {"label": c["label"], "return_pct": round(c["return"] * 100.0, 2)}
                for c in cy[-10:]
            ]

    return {
        "available": True,
        "kpis": kpis,
        "distribution_histogram": dist_hist,
        "reference_categories": ref_bars,
        "monthly_trend": monthly_trend,
        "annual_trend": annual_trend,
        "proxy_code": proxy_code,
    }

