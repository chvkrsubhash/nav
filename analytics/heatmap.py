"""Category Performance Heatmap using configured reference funds."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional
import numpy as np

from analytics.returns import calendar_year_returns
from database.queries import get_multi_nav_series
from database.schema import load_dataset_metadata, load_reference_funds


def compute_category_heatmap(
    fund_type: Optional[str] = None,
    selected_categories: Optional[list[str]] = None,
    start_year: Optional[int] = None,
    end_year: Optional[int] = None,
) -> dict[str, Any]:
    """Build annual return matrix across reference fund categories and summary metrics."""
    ref_map = load_reference_funds()
    meta = load_dataset_metadata()
    max_date_str = meta.get("max_date")
    latest_dataset_year = date.fromisoformat(max_date_str).year if max_date_str else None

    target_items: list[tuple[str, str, int]] = []
    for ftype, cats in ref_map.items():
        if fund_type and fund_type != "ALL" and ftype != fund_type:
            continue
        for cat_name, code in cats.items():
            if selected_categories and cat_name not in selected_categories:
                continue
            target_items.append((ftype, cat_name, int(code)))

    if not target_items:
        return {"categories": [], "years": [], "matrix": [], "summary": {}}

    codes = [item[2] for item in target_items]
    series_map = get_multi_nav_series(codes)

    cat_year_returns: dict[str, dict[int, dict]] = {}
    all_years: set[int] = set()

    for ftype, cat_name, code in target_items:
        dates, navs = series_map.get(code, ([], []))
        cy_list = calendar_year_returns(dates, navs, latest_dataset_year=latest_dataset_year)
        yr_dict: dict[int, dict] = {}
        for item in cy_list:
            yr = item["year"]
            if start_year and yr < start_year:
                continue
            if end_year and yr > end_year:
                continue
            yr_dict[yr] = item
            all_years.add(yr)
        cat_year_returns[f"{cat_name} ({ftype})"] = yr_dict

    sorted_years = sorted(all_years)
    year_labels = []
    for yr in sorted_years:
        is_ytd = any(yr in d and d[yr]["is_ytd"] for d in cat_year_returns.values())
        year_labels.append(f"{yr} YTD" if is_ytd else str(yr))

    categories = list(cat_year_returns.keys())
    matrix: list[list[Optional[float]]] = []
    flat_obs: list[tuple[str, str, float]] = []

    consistent_positive: list[dict[str, Any]] = []

    for cat_label in categories:
        row: list[Optional[float]] = []
        valid_rets: list[float] = []
        for idx, yr in enumerate(sorted_years):
            obs = cat_year_returns[cat_label].get(yr)
            if obs is not None:
                ret_pct = round(obs["return"] * 100.0, 2)
                row.append(ret_pct)
                valid_rets.append(ret_pct)
                flat_obs.append((cat_label, year_labels[idx], ret_pct))
            else:
                row.append(None)
        matrix.append(row)
        if valid_rets and all(r > 0 for r in valid_rets):
            consistent_positive.append(
                {"category": cat_label, "observations": len(valid_rets)}
            )

    if flat_obs:
        highest = max(flat_obs, key=lambda x: x[2])
        lowest = min(flat_obs, key=lambda x: x[2])
        avg_ret = float(np.mean([x[2] for x in flat_obs]))
        pos_rate = float(sum(1 for x in flat_obs if x[2] > 0) / len(flat_obs) * 100.0)
        summary = {
            "highest": {"category": highest[0], "year": highest[1], "return_pct": highest[2]},
            "lowest": {"category": lowest[0], "year": lowest[1], "return_pct": lowest[2]},
            "average_return_pct": round(avg_ret, 2),
            "positive_return_rate": round(pos_rate, 2),
            "total_observations": len(flat_obs),
            "consistent_positive": consistent_positive,
        }
    else:
        summary = {}

    return {
        "categories": categories,
        "years": year_labels,
        "raw_years": sorted_years,
        "matrix": matrix,
        "summary": summary,
    }

