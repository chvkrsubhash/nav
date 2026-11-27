"""Service layer for actual category-wide returns, validated PRI indices, and screener metadata."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Optional
import numpy as np

from analytics.drawdown import drawdown_and_recovery
from analytics.returns import cagr, daily_returns, total_return
from analytics.risk import annualized_volatility
from config import (
    CATEGORY_RETURNS_PARQUET_PATH,
    INDEX_MASTER_PARQUET_PATH,
    SCHEME_METADATA_PARQUET_PATH,
)
from database.connection import get_connection
from database.metadata_queries import get_index_series, list_validated_indices


def compute_actual_category_heatmap(
    plan_mode: str = "Direct",
    metric: str = "equal_weighted",
    category_group: str = "ALL",
    selected_categories: Optional[list[str]] = None,
    start_year: Optional[int] = None,
    end_year: Optional[int] = None,
) -> dict[str, Any]:
    """Compute calendar-year category heatmap from category_returns.parquet (Direct or Regular Growth)."""
    if not CATEGORY_RETURNS_PARQUET_PATH.exists():
        return {"categories": [], "years": [], "matrix": [], "summary": {}}

    pq = str(CATEGORY_RETURNS_PARQUET_PATH).replace("\\", "/")
    clauses = ["plan_mode = ?"]
    params: list[Any] = [plan_mode]

    grp_map = {
        "Debt": "Debt Scheme",
        "Equity": "Equity Scheme",
        "Hybrid": "Hybrid Scheme",
        "Other": "Other Scheme",
    }
    if category_group and category_group != "ALL":
        if category_group in grp_map:
            clauses.append("category_group = ?")
            params.append(grp_map[category_group])
        elif category_group == "Sectoral":
            clauses.append("category_sub IN ('Sectoral Fund', 'Sectoral/Thematic', 'Thematic Fund')")
        elif category_group == "Index":
            clauses.append("category_sub IN ('Index Funds')")
        else:
            clauses.append("category_group = ?")
            params.append(category_group)

    if start_year is not None:
        clauses.append("yr >= ?")
        params.append(int(start_year))
    if end_year is not None:
        clauses.append("yr <= ?")
        params.append(int(end_year))

    where = " AND ".join(clauses)
    ret_col = "median_return" if metric == "median" else "eq_weighted_return"

    with get_connection(read_only=True) as conn:
        rows = conn.execute(
            f"""
            SELECT category_group, category_sub, yr,
                   EXP(SUM(LN(GREATEST(1.0 + {ret_col}, 0.001)))) - 1.0 AS ann_ret,
                   COUNT(*) AS months_obs,
                   ROUND(AVG(fund_count), 0) AS avg_funds
            FROM read_parquet('{pq}')
            WHERE {where}
            GROUP BY 1, 2, 3
            HAVING COUNT(*) >= 1
            ORDER BY 1, 2, 3
            """,
            params,
        ).fetchall()

    if not rows:
        return {"categories": [], "years": [], "matrix": [], "summary": {}}

    years = sorted({int(r[2]) for r in rows})
    max_yr = years[-1]
    max_months_in_last = max((int(r[4]) for r in rows if int(r[2]) == max_yr), default=12)
    year_labels = [f"{y} YTD" if (y == max_yr and max_months_in_last < 12) else str(y) for y in years]

    selected_set = set(selected_categories) if selected_categories else None
    cat_map: dict[str, dict[int, tuple[float, int]]] = defaultdict(dict)
    for grp, sub, yr, ret, _, avg_f in rows:
        label = f"{sub} ({grp.replace(' Scheme', '')})"
        if selected_set and sub not in selected_set and label not in selected_set:
            continue
        cat_map[label][int(yr)] = (round(float(ret) * 100.0, 2), int(avg_f))

    categories = sorted(cat_map.keys())
    matrix: list[list[Optional[float]]] = []
    fund_counts: list[list[Optional[int]]] = []
    flat_obs: list[tuple[str, str, float]] = []
    consistent_pos: list[dict[str, Any]] = []

    for cat in categories:
        row: list[Optional[float]] = []
        f_row: list[Optional[int]] = []
        valid_rets: list[float] = []
        for idx, yr in enumerate(years):
            obs = cat_map[cat].get(yr)
            if obs is not None:
                val, fc = obs
                row.append(val)
                f_row.append(fc)
                valid_rets.append(val)
                flat_obs.append((cat, year_labels[idx], val))
            else:
                row.append(None)
                f_row.append(None)
        matrix.append(row)
        fund_counts.append(f_row)
        if valid_rets and all(r > 0 for r in valid_rets):
            consistent_pos.append({"category": cat, "observations": len(valid_rets)})

    summary: dict[str, Any] = {}
    if flat_obs:
        hi = max(flat_obs, key=lambda x: x[2])
        lo = min(flat_obs, key=lambda x: x[2])
        summary = {
            "highest": {"category": hi[0], "year": hi[1], "return_pct": hi[2]},
            "lowest": {"category": lo[0], "year": lo[1], "return_pct": lo[2]},
            "average_return_pct": round(float(np.mean([x[2] for x in flat_obs])), 2),
            "positive_return_rate": round(sum(1 for x in flat_obs if x[2] > 0) / len(flat_obs) * 100.0, 2),
            "total_observations": len(flat_obs),
            "consistent_positive": consistent_pos,
        }

    return {
        "mode": "actual_category",
        "plan_mode": plan_mode,
        "metric": metric,
        "methodology_note": "Historical performance grouped using available scheme classifications. Historical category changes may not be fully represented.",
        "categories": categories,
        "years": year_labels,
        "matrix": matrix,
        "fund_counts": fund_counts,
        "summary": summary,
    }


def compute_index_heatmap(
    index_group: str = "ALL",
    selected_indices: Optional[list[str]] = None,
    start_year: Optional[int] = None,
    end_year: Optional[int] = None,
) -> dict[str, Any]:
    """Compute calendar-year PRI return heatmap for the 18 validated Indian market indices."""
    if not INDEX_MASTER_PARQUET_PATH.exists():
        return {"categories": [], "years": [], "matrix": [], "summary": {}}

    pq = str(INDEX_MASTER_PARQUET_PATH).replace("\\", "/")
    clauses = ["index_value > 0"]
    params: list[Any] = []
    if index_group and index_group != "ALL":
        grp_norm = "Broad Market" if index_group in ("Broad Market", "Index") else index_group
        if grp_norm in ("Broad Market", "Sectoral", "Thematic"):
            clauses.append("index_group = ?")
            params.append(grp_norm)

    where = " AND ".join(clauses)
    with get_connection(read_only=True) as conn:
        rows = conn.execute(
            f"""
            WITH yr_end AS (
                SELECT index_name, index_group, YEAR(date) AS yr,
                       FIRST(index_value ORDER BY date) AS first_val,
                       LAST(index_value ORDER BY date) AS end_val,
                       MAX(date) AS max_d
                FROM read_parquet('{pq}')
                WHERE {where}
                GROUP BY 1, 2, 3
            ),
            yr_ret AS (
                SELECT index_name, index_group, yr, max_d,
                       COALESCE(LAG(end_val) OVER (PARTITION BY index_name ORDER BY yr), first_val) AS base_val,
                       end_val
                FROM yr_end
            )
            SELECT index_name, index_group, yr, (end_val / base_val) - 1.0 AS ann_ret, max_d
            FROM yr_ret
            WHERE base_val > 0
            ORDER BY 2, 1, 3
            """,
            params,
        ).fetchall()

    if start_year is not None:
        rows = [r for r in rows if int(r[2]) >= int(start_year)]
    if end_year is not None:
        rows = [r for r in rows if int(r[2]) <= int(end_year)]

    if not rows:
        return {"categories": [], "years": [], "matrix": [], "summary": {}}

    years = sorted({int(r[2]) for r in rows})
    max_yr = years[-1]
    max_d_last = max((r[4] for r in rows if int(r[2]) == max_yr), default=None)
    is_last_ytd = max_d_last is not None and (max_d_last.month < 12 or max_d_last.day < 26)
    year_labels = [f"{y} YTD" if (y == max_yr and is_last_ytd) else str(y) for y in years]

    sel_set = set(selected_indices) if selected_indices else None
    cat_map: dict[str, dict[int, float]] = defaultdict(dict)
    for name, grp, yr, ret, _ in rows:
        if sel_set and name not in sel_set and f"{name} ({grp})" not in sel_set:
            continue
        cat_map[name][int(yr)] = round(float(ret) * 100.0, 2)

    categories = list(cat_map.keys())
    matrix: list[list[Optional[float]]] = []
    flat_obs: list[tuple[str, str, float]] = []
    consistent_pos: list[dict[str, Any]] = []

    for cat in categories:
        row: list[Optional[float]] = []
        valid_rets: list[float] = []
        for idx, yr in enumerate(years):
            val = cat_map[cat].get(yr)
            row.append(val)
            if val is not None:
                valid_rets.append(val)
                flat_obs.append((cat, year_labels[idx], val))
        matrix.append(row)
        if valid_rets and all(r > 0 for r in valid_rets):
            consistent_pos.append({"category": cat, "observations": len(valid_rets)})

    summary: dict[str, Any] = {}
    if flat_obs:
        hi = max(flat_obs, key=lambda x: x[2])
        lo = min(flat_obs, key=lambda x: x[2])
        summary = {
            "highest": {"category": hi[0], "year": hi[1], "return_pct": hi[2]},
            "lowest": {"category": lo[0], "year": lo[1], "return_pct": lo[2]},
            "average_return_pct": round(float(np.mean([x[2] for x in flat_obs])), 2),
            "positive_return_rate": round(sum(1 for x in flat_obs if x[2] > 0) / len(flat_obs) * 100.0, 2),
            "total_observations": len(flat_obs),
            "consistent_positive": consistent_pos,
        }

    return {
        "mode": "indices_pri",
        "methodology_note": "Validated Indian Market Indices (Price Return Index - PRI, excluding reinvested dividends). Nifty Next 50 and Nifty Media are quarantined.",
        "categories": categories,
        "years": year_labels,
        "matrix": matrix,
        "summary": summary,
    }


def compute_validated_indices_overview(duration: str = "1Y") -> dict[str, Any]:
    """Compute performance, volatility, and drawdown summary for all 18 validated Indian PRI indices."""
    indices = list_validated_indices()
    if not indices:
        return {"available": False, "indices": []}

    dur_days = {"1M": 30, "3M": 91, "6M": 182, "1Y": 365, "3Y": 1095, "5Y": 1826, "10Y": 3652}.get(duration, 365)
    rows = []
    latest_overall = None

    for meta in indices:
        dates, vals, _ = get_index_series(meta["index_id"])
        if len(dates) < 2:
            continue
        end_d = dates[-1]
        if latest_overall is None or end_d > latest_overall:
            latest_overall = end_d

        cutoff = end_d - timedelta(days=dur_days)
        sub_pairs = [(d, v) for d, v in zip(dates, vals) if d >= cutoff]
        if len(sub_pairs) < 2:
            sub_pairs = list(zip(dates, vals))

        s_d, s_v = sub_pairs[0][0], sub_pairs[0][1]
        e_d, e_v = sub_pairs[-1][0], sub_pairs[-1][1]
        days = (e_d - s_d).days
        tot_r = total_return(s_v, e_v)
        cagr_r = cagr(s_v, e_v, days)
        rets = daily_returns([p[1] for p in sub_pairs])
        vol = annualized_volatility(rets, 252)
        dd = drawdown_and_recovery([p[0] for p in sub_pairs], [p[1] for p in sub_pairs])

        rows.append({
            "index_id": meta["index_id"],
            "index_name": meta["index_name"],
            "index_group": meta["index_group"],
            "index_type": "PRI",
            "latest_date": e_d.isoformat(),
            "latest_value": round(e_v, 2),
            "return_pct": round(tot_r * 100.0, 2) if tot_r is not None else None,
            "cagr_pct": round(cagr_r * 100.0, 2) if cagr_r is not None else None,
            "volatility_pct": round(vol * 100.0, 2) if vol is not None else None,
            "max_drawdown_pct": round(dd["max_drawdown"] * 100.0, 2) if dd["max_drawdown"] is not None else None,
            "observations": len(sub_pairs),
        })

    return {
        "available": True,
        "latest_data_date": latest_overall.isoformat() if latest_overall else None,
        "return_type_note": "All index series are Price Return Indices (PRI) excluding reinvested dividends.",
        "indices": rows,
    }


def get_screener_filter_options() -> dict[str, list[str]]:
    """Return distinct AMCs, category groups, subcategories, and riskometers for Fund Screener."""
    if not SCHEME_METADATA_PARQUET_PATH.exists():
        return {"amcs": [], "category_groups": [], "category_subs": [], "riskometers": []}
    pq = str(SCHEME_METADATA_PARQUET_PATH).replace("\\", "/")
    with get_connection(read_only=True) as conn:
        amcs = [r[0] for r in conn.execute(f"SELECT DISTINCT amc FROM read_parquet('{pq}') WHERE amc IS NOT NULL AND TRIM(amc) <> '' ORDER BY 1").fetchall()]
        grps = [r[0] for r in conn.execute(f"SELECT DISTINCT category_group FROM read_parquet('{pq}') WHERE category_group IS NOT NULL AND TRIM(category_group) <> '' ORDER BY 1").fetchall()]
        subs = [r[0] for r in conn.execute(f"SELECT DISTINCT category_sub FROM read_parquet('{pq}') WHERE category_sub IS NOT NULL AND TRIM(category_sub) <> '' ORDER BY 1").fetchall()]
        risks = [r[0] for r in conn.execute(f"SELECT DISTINCT riskometer FROM read_parquet('{pq}') WHERE riskometer IS NOT NULL AND TRIM(riskometer) <> '' ORDER BY 1").fetchall()]
    return {"amcs": amcs, "category_groups": grps, "category_subs": subs, "riskometers": risks}

