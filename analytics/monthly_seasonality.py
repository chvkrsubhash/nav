"""Comprehensive Monthly Seasonality, Streaks & Calendar-Month Distribution Engine."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date
from typing import Any, Optional, Sequence
import numpy as np

from analytics.returns import total_return
from analytics.seasonality import MIN_CONSISTENCY_OBSERVATIONS


def _extract_monthly_returns(
    dates: Sequence[date],
    navs: Sequence[float],
    start_year: Optional[int] = None,
    end_year: Optional[int] = None,
) -> list[tuple[tuple[int, int], float]]:
    """Compute consecutive month-end returns using last valid NAV within 7 days of month-end."""
    if len(dates) < 2 or len(dates) != len(navs):
        return []

    month_ends: dict[tuple[int, int], tuple[date, float]] = {}
    for d, v in zip(dates, navs):
        if d is not None and v is not None and v > 0 and np.isfinite(v):
            key = (d.year, d.month)
            if key not in month_ends or d > month_ends[key][0]:
                month_ends[key] = (d, float(v))

    sorted_keys = sorted(month_ends.keys())
    if len(sorted_keys) < 2:
        return []

    # Exclude trailing incomplete month (last valid NAV more than 6 days before month-end)
    last_y, last_m = sorted_keys[-1]
    last_obs = month_ends[(last_y, last_m)][0]
    days_in_last = calendar.monthrange(last_y, last_m)[1]
    if last_obs.day < days_in_last - 6:
        sorted_keys = sorted_keys[:-1]

    # Enforce 7-calendar-day boundary per month-end observation
    valid_keys = []
    for y, m in sorted_keys:
        obs_d, _ = month_ends[(y, m)]
        dim = calendar.monthrange(y, m)[1]
        if obs_d.day >= dim - 6:
            valid_keys.append((y, m))

    monthly_returns: list[tuple[tuple[int, int], float]] = []
    for i in range(1, len(valid_keys)):
        pk, ck = valid_keys[i - 1], valid_keys[i]
        if (ck[0] - pk[0]) * 12 + (ck[1] - pk[1]) != 1:
            continue
        if start_year is not None and ck[0] < start_year:
            continue
        if end_year is not None and ck[0] > end_year:
            continue
        ret = total_return(month_ends[pk][1], month_ends[ck][1])
        if ret is not None:
            monthly_returns.append((ck, ret))
    return monthly_returns


def _longest_streaks(monthly_returns: list[tuple[tuple[int, int], float]]) -> tuple[int, int]:
    """Calculate longest consecutive positive and negative streaks; missing months interrupt streaks."""
    max_pos = 0
    max_neg = 0
    cur_pos = 0
    cur_neg = 0
    prev_key: Optional[tuple[int, int]] = None

    for key, ret in monthly_returns:
        if prev_key is not None:
            diff = (key[0] - prev_key[0]) * 12 + (key[1] - prev_key[1])
            if diff != 1:
                cur_pos = 0
                cur_neg = 0

        if ret > 0:
            cur_pos += 1
            cur_neg = 0
            max_pos = max(max_pos, cur_pos)
        elif ret < 0:
            cur_neg += 1
            cur_pos = 0
            max_neg = max(max_neg, cur_neg)
        else:
            cur_pos = 0
            cur_neg = 0
        prev_key = key

    return max_pos, max_neg


def analyze_monthly_seasonality(
    dates: Sequence[date],
    adj_navs: Sequence[float],
    start_year: Optional[int] = None,
    end_year: Optional[int] = None,
    ref_dates: Optional[Sequence[date]] = None,
    ref_navs: Optional[Sequence[float]] = None,
    ref_name: Optional[str] = None,
) -> dict[str, Any]:
    """Full calendar-month seasonality matrix, 15 summary cards, 12-month stats, and distributions."""
    monthly_returns = _extract_monthly_returns(dates, adj_navs, start_year, end_year)
    if not monthly_returns:
        raise ValueError("Insufficient completed monthly observations for seasonality analysis.")

    rets_arr = np.array([r for _, r in monthly_returns], dtype=np.float64)
    total_obs = len(monthly_returns)
    pos_obs = int(np.sum(rets_arr > 0))
    win_pct = (pos_obs / total_obs) * 100.0

    best_k, best_r = max(monthly_returns, key=lambda x: x[1])
    worst_k, worst_r = min(monthly_returns, key=lambda x: x[1])
    long_pos, long_neg = _longest_streaks(monthly_returns)

    # Group by calendar month 1..12
    by_month: dict[int, list[float]] = defaultdict(list)
    by_year: dict[int, dict[int, float]] = defaultdict(dict)
    for (y, m), r in monthly_returns:
        by_month[m].append(r)
        by_year[y][m] = round(r * 100.0, 2)

    calendar_table: list[dict[str, Any]] = []
    eligible: list[tuple[int, float, int]] = []

    for m in range(1, 13):
        vals = by_month.get(m, [])
        n = len(vals)
        if n > 0:
            arr = np.asarray(vals, dtype=np.float64)
            p_cnt = int(np.sum(arr > 0))
            neg_cnt = int(np.sum(arr < 0))
            zero_cnt = int(np.sum(arr == 0))
            wr = (p_cnt / n) * 100.0
            std_pct = float(np.std(arr, ddof=1) * 100.0) if n >= 2 else None
            row = {
                "month_num": m,
                "month": calendar.month_name[m],
                "month_abbr": calendar.month_abbr[m],
                "observations": n,
                "positive_count": p_cnt,
                "negative_count": neg_cnt,
                "zero_count": zero_cnt,
                "avg_return": round(float(np.mean(arr) * 100.0), 2),
                "median_return": round(float(np.median(arr) * 100.0), 2),
                "max_return": round(float(np.max(arr) * 100.0), 2),
                "min_return": round(float(np.min(arr) * 100.0), 2),
                "std_dev": round(std_pct, 2) if std_pct is not None else None,
                "win_rate": round(wr, 2),
            }
            if n >= MIN_CONSISTENCY_OBSERVATIONS:
                eligible.append((m, wr, n))
        else:
            row = {
                "month_num": m,
                "month": calendar.month_name[m],
                "month_abbr": calendar.month_abbr[m],
                "observations": 0,
                "positive_count": 0,
                "negative_count": 0,
                "zero_count": 0,
                "avg_return": None,
                "median_return": None,
                "max_return": None,
                "min_return": None,
                "std_dev": None,
                "win_rate": None,
            }
        calendar_table.append(row)

    if eligible:
        eligible_best = sorted(eligible, key=lambda x: (-round(x[1], 9), -x[2], x[0]))
        eligible_worst = sorted(eligible, key=lambda x: (round(x[1], 9), -x[2], x[0]))
        most_m, most_wr, _ = eligible_best[0]
        least_m, least_wr, _ = eligible_worst[0]
        most_consistent = calendar.month_name[most_m]
        most_consistent_wr = round(most_wr, 2)
        least_consistent = calendar.month_name[least_m]
        least_consistent_wr = round(least_wr, 2)
    else:
        most_consistent = "Insufficient History"
        most_consistent_wr = None
        least_consistent = "Insufficient History"
        least_consistent_wr = None

    years_sorted = sorted(by_year.keys())
    month_abbrs = [calendar.month_abbr[m] for m in range(1, 13)]
    heatmap_matrix = [
        [by_year[y].get(m) for m in range(1, 13)]
        for y in years_sorted
    ]

    # Distribution histogram of monthly returns (%)
    rets_pct = rets_arr * 100.0
    hist_counts, hist_edges = np.histogram(rets_pct, bins=min(16, max(6, total_obs // 4)))
    hist_bins = [f"{hist_edges[i]:.1f}% to {hist_edges[i+1]:.1f}%" for i in range(len(hist_counts))]

    # Top 5 best and worst historical months
    sorted_obs = sorted(monthly_returns, key=lambda x: x[1])
    worst_5 = [{"label": f"{calendar.month_abbr[k[1]]} {k[0]}", "return_pct": round(r * 100.0, 2)} for k, r in sorted_obs[:5]]
    best_5 = [{"label": f"{calendar.month_abbr[k[1]]} {k[0]}", "return_pct": round(r * 100.0, 2)} for k, r in sorted_obs[-5:][::-1]]

    # Optional reference fund seasonality comparison
    ref_comparison = None
    if ref_dates and ref_navs:
        ref_rets = _extract_monthly_returns(ref_dates, ref_navs, start_year, end_year)
        if ref_rets:
            ref_by_m: dict[int, list[float]] = defaultdict(list)
            for (_, m), r in ref_rets:
                ref_by_m[m].append(r * 100.0)
            ref_comparison = {
                "name": ref_name or "Reference Fund",
                "avg_by_month": [round(float(np.mean(ref_by_m[m])), 2) if ref_by_m[m] else None for m in range(1, 13)],
                "obs_by_month": [len(ref_by_m[m]) for m in range(1, 13)],
            }

    return {
        "summary": {
            "best_month_year": f"{calendar.month_abbr[best_k[1]]} {best_k[0]}",
            "best_monthly_return": round(best_r * 100.0, 2),
            "worst_month_year": f"{calendar.month_abbr[worst_k[1]]} {worst_k[0]}",
            "worst_monthly_return": round(worst_r * 100.0, 2),
            "most_consistent_month": most_consistent,
            "most_consistent_win_rate": most_consistent_wr,
            "least_consistent_month": least_consistent,
            "least_consistent_win_rate": least_consistent_wr,
            "avg_monthly_return": round(float(np.mean(rets_pct)), 2),
            "median_monthly_return": round(float(np.median(rets_pct)), 2),
            "monthly_volatility": round(float(np.std(rets_pct, ddof=1)), 2) if total_obs >= 2 else None,
            "winning_months_pct": round(win_pct, 2),
            "longest_positive_streak": long_pos,
            "longest_negative_streak": long_neg,
            "total_observations": total_obs,
        },
        "heatmap": {
            "years": [str(y) for y in years_sorted],
            "months": month_abbrs,
            "matrix": heatmap_matrix,
        },
        "calendar_table": calendar_table,
        "distribution": {
            "bins": hist_bins,
            "counts": [int(c) for c in hist_counts],
        },
        "extremes": {
            "best": best_5,
            "worst": worst_5,
        },
        "ref_comparison": ref_comparison,
    }

