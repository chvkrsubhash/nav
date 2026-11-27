"""Peer Fund Analysis: 2 funds + 1 reference fund aligned comparison."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional
import numpy as np

from analytics.drawdown import max_drawdown
from analytics.returns import (
    cagr,
    calendar_year_returns,
    compute_annualization_factor,
    daily_returns,
    downsample_series,
    excess_return,
    final_investment_value,
    gain_loss,
    total_return,
)
from analytics.risk import (
    annualized_volatility,
    beta_alpha_tracking_error,
    sharpe_ratio,
    sortino_ratio,
)
from config import CHART_MAX_POINTS, DEFAULT_INITIAL_INVESTMENT


def _align_common_dates(
    series_map: dict[int, tuple[list[date], list[float]]],
) -> tuple[list[date], dict[int, np.ndarray]]:
    """Align multiple (dates, navs) series onto their common intersection of dates."""
    if not series_map:
        return [], {}
    date_sets = [set(d) for d, _ in series_map.values()]
    common_dates = sorted(set.intersection(*date_sets)) if date_sets else []
    if not common_dates:
        return [], {}

    aligned: dict[int, np.ndarray] = {}
    for code, (dates, navs) in series_map.items():
        lookup = dict(zip(dates, navs))
        aligned[code] = np.array([lookup[d] for d in common_dates], dtype=np.float64)
    return common_dates, aligned


def compute_peer_analysis(
    fund1_info: dict[str, Any],
    fund2_info: dict[str, Any],
    ref_info: dict[str, Any],
    windowed_series: dict[int, tuple[list[date], list[float]]],
    full_series: dict[int, tuple[list[date], list[float]]],
    latest_dataset_year: Optional[int] = None,
) -> dict[str, Any]:
    """Compute all 13 peer comparison metrics, charts, and calendar-year returns."""
    codes = [fund1_info["scheme_code"], fund2_info["scheme_code"], ref_info["scheme_code"]]
    common_dates, aligned = _align_common_dates({c: windowed_series[c] for c in codes})

    if len(common_dates) < 2:
        return {"error": "Insufficient overlapping historical dates across the three selected funds."}

    start_date = common_dates[0]
    end_date = common_dates[-1]
    actual_days = (end_date - start_date).days
    ann_factor = compute_annualization_factor(common_dates)

    # Compute periodic returns on aligned dates
    ret_arrays: dict[int, np.ndarray] = {}
    for c in codes:
        ret_arrays[c] = daily_returns(aligned[c])

    # Ensure equal length for regression (in case any zero/invalid value was filtered)
    ref_rets = ret_arrays[ref_info["scheme_code"]]
    ref_tot_ret = total_return(float(aligned[ref_info["scheme_code"]][0]), float(aligned[ref_info["scheme_code"]][-1]))

    fund_stats: dict[int, dict[str, Any]] = {}
    for info in [fund1_info, fund2_info, ref_info]:
        c = info["scheme_code"]
        arr = aligned[c]
        s_nav = float(arr[0])
        e_nav = float(arr[-1])
        fv = final_investment_value(DEFAULT_INITIAL_INVESTMENT, s_nav, e_nav)
        gl = gain_loss(fv, DEFAULT_INITIAL_INVESTMENT)
        tot_ret = total_return(s_nav, e_nav)
        cagr_val = cagr(s_nav, e_nav, actual_days)
        ex_ret = excess_return(tot_ret, ref_tot_ret) if c != ref_info["scheme_code"] else 0.0

        rets = ret_arrays[c]
        vol = annualized_volatility(rets, ann_factor)
        mdd = max_drawdown(arr)
        sharpe = sharpe_ratio(rets, annualization_factor=ann_factor)
        sortino = sortino_ratio(rets, annualization_factor=ann_factor)

        if c == ref_info["scheme_code"]:
            rel = {"beta": 1.0, "alpha": 0.0, "tracking_error": 0.0}
        elif len(rets) == len(ref_rets):
            rel = beta_alpha_tracking_error(rets, ref_rets, annualization_factor=ann_factor)
        else:
            rel = {"beta": None, "alpha": None, "tracking_error": None}

        fund_stats[c] = {
            "scheme_code": c,
            "scheme_name": info["scheme_name"],
            "start_nav": s_nav,
            "end_nav": e_nav,
            "initial_investment": DEFAULT_INITIAL_INVESTMENT,
            "final_value": fv,
            "gain_loss": gl,
            "total_return": tot_ret,
            "cagr": cagr_val,
            "excess_return": ex_ret,
            "ann_volatility": vol,
            "max_drawdown": mdd,
            "sharpe": sharpe,
            "sortino": sortino,
            "alpha": rel["alpha"],
            "beta": rel["beta"],
            "tracking_error": rel["tracking_error"],
        }

    # Normalized ₹10,000 growth & raw NAV chart series (downsampled for rendering only)
    nav_chart = []
    growth_chart = []
    for info in [fund1_info, fund2_info, ref_info]:
        c = info["scheme_code"]
        arr = aligned[c]
        ds_dates, ds_navs = downsample_series(common_dates, arr, CHART_MAX_POINTS)
        norm_arr = DEFAULT_INITIAL_INVESTMENT * (arr / arr[0])
        _, ds_norm = downsample_series(common_dates, norm_arr, CHART_MAX_POINTS)
        nav_chart.append({"name": info["scheme_name"], "dates": ds_dates, "values": ds_norm if False else ds_navs})
        growth_chart.append({"name": info["scheme_name"], "dates": ds_dates, "values": ds_norm})

    # Calendar-year returns (latest 4 available years independently of main duration filter)
    cal_years_by_fund = {}
    all_years = set()
    for info in [fund1_info, fund2_info, ref_info]:
        c = info["scheme_code"]
        f_dates, f_navs = full_series.get(c, ([], []))
        cy = calendar_year_returns(f_dates, f_navs, latest_dataset_year=latest_dataset_year)
        cy_map = {item["year"]: item for item in cy}
        cal_years_by_fund[c] = cy_map
        all_years.update(cy_map.keys())

    recent_years = sorted(all_years)[-4:]
    calendar_chart = {
        "years": [
            cal_years_by_fund[codes[0]].get(y, cal_years_by_fund[codes[1]].get(y, cal_years_by_fund[codes[2]].get(y, {}))).get("label", str(y))
            for y in recent_years
        ],
        "series": [
            {
                "name": info["scheme_name"],
                "values": [
                    round(cal_years_by_fund[info["scheme_code"]][y]["return"] * 100.0, 2)
                    if y in cal_years_by_fund[info["scheme_code"]]
                    else None
                    for y in recent_years
                ],
            }
            for info in [fund1_info, fund2_info, ref_info]
        ],
    }

    # Risk-return scatter (X = annualized volatility %, Y = CAGR %)
    scatter = [
        {
            "name": info["scheme_name"],
            "volatility": round(fund_stats[info["scheme_code"]]["ann_volatility"] * 100.0, 2)
            if fund_stats[info["scheme_code"]]["ann_volatility"] is not None
            else None,
            "cagr": round(fund_stats[info["scheme_code"]]["cagr"] * 100.0, 2)
            if fund_stats[info["scheme_code"]]["cagr"] is not None
            else None,
        }
        for info in [fund1_info, fund2_info, ref_info]
    ]

    return {
        "common_start_date": start_date.isoformat(),
        "common_end_date": end_date.isoformat(),
        "actual_days": actual_days,
        "actual_years": round(actual_days / 365.25, 2),
        "fund1": fund_stats[fund1_info["scheme_code"]],
        "fund2": fund_stats[fund2_info["scheme_code"]],
        "reference": fund_stats[ref_info["scheme_code"]],
        "nav_chart": nav_chart,
        "growth_chart": growth_chart,
        "calendar_chart": calendar_chart,
        "scatter": scatter,
    }

