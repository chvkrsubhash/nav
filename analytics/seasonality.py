"""Monthly performance and calendar-month consistency calculations."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date
from typing import Optional, Sequence

from analytics.returns import total_return

MIN_CONSISTENCY_OBSERVATIONS = 3


def monthly_performance_metrics(dates: Sequence[date], navs: Sequence[float]) -> dict:
    """Compute monthly return statistics from valid month-end adjusted NAV observations.

    Excludes incomplete trailing months. Requires >= 3 observations per calendar month
    for consistency ranking.
    """
    if len(dates) < 2 or len(dates) != len(navs):
        return _empty_monthly_metrics()

    # Collect last valid observation per (year, month)
    month_ends: dict[tuple[int, int], tuple[date, float]] = {}
    for d, v in zip(dates, navs):
        if v is not None and v > 0:
            key = (d.year, d.month)
            if key not in month_ends or d > month_ends[key][0]:
                month_ends[key] = (d, float(v))

    sorted_keys = sorted(month_ends.keys())
    if len(sorted_keys) < 2:
        return _empty_monthly_metrics()

    # Check if the very last month in the series is incomplete
    last_key = sorted_keys[-1]
    last_obs_date = month_ends[last_key][0]
    days_in_last_month = calendar.monthrange(last_key[0], last_key[1])[1]
    if last_obs_date.day < days_in_last_month - 4:
        # Exclude incomplete trailing month
        sorted_keys = sorted_keys[:-1]

    if len(sorted_keys) < 2:
        return _empty_monthly_metrics()

    monthly_returns: list[tuple[tuple[int, int], float]] = []
    for i in range(1, len(sorted_keys)):
        prev_key = sorted_keys[i - 1]
        curr_key = sorted_keys[i]
        # Ensure consecutive calendar months or valid prior month-end
        # (even if a fund had a missing month, we only compute month-to-month when consecutive)
        prev_y, prev_m = prev_key
        curr_y, curr_m = curr_key
        month_diff = (curr_y - prev_y) * 12 + (curr_m - prev_m)
        if month_diff != 1:
            continue
        ret = total_return(month_ends[prev_key][1], month_ends[curr_key][1])
        if ret is not None:
            monthly_returns.append((curr_key, ret))

    if not monthly_returns:
        return _empty_monthly_metrics()

    total_months = len(monthly_returns)
    winning_count = sum(1 for _, r in monthly_returns if r > 0)
    winning_months_pct = (winning_count / total_months) * 100.0

    best_key, best_ret = max(monthly_returns, key=lambda x: x[1])
    best_month_label = f"{calendar.month_abbr[best_key[1]]} {best_key[0]}"

    # Group by calendar month (1..12)
    by_cal_month: dict[int, list[float]] = defaultdict(list)
    for (_, m), r in monthly_returns:
        by_cal_month[m].append(r)

    eligible_months = []
    for m, rets in by_cal_month.items():
        if len(rets) >= MIN_CONSISTENCY_OBSERVATIONS:
            win_rate = (sum(1 for r in rets if r > 0) / len(rets)) * 100.0
            eligible_months.append((m, win_rate, len(rets)))

    if not eligible_months:
        most_consistent_month = "Insufficient History"
        consistent_month_win_rate: Optional[float] = None
        consistent_month_obs = 0
    else:
        # Sort by highest win_rate desc, then more observations desc, then calendar order asc
        eligible_months.sort(key=lambda x: (-round(x[1], 9), -x[2], x[0]))
        top_m, top_wr, top_n = eligible_months[0]
        most_consistent_month = calendar.month_name[top_m]
        consistent_month_win_rate = top_wr
        consistent_month_obs = top_n

    return {
        "total_valid_months": total_months,
        "winning_months_pct": winning_months_pct,
        "best_month": best_month_label,
        "best_monthly_return": best_ret,
        "most_consistent_month": most_consistent_month,
        "consistent_month_win_rate": consistent_month_win_rate,
        "consistent_month_obs": consistent_month_obs,
        "monthly_series": [
            {"year": k[0], "month": k[1], "label": f"{calendar.month_abbr[k[1]]} {k[0]}", "return": r}
            for k, r in monthly_returns
        ],
    }


def _empty_monthly_metrics() -> dict:
    return {
        "total_valid_months": 0,
        "winning_months_pct": None,
        "best_month": "Insufficient History",
        "best_monthly_return": None,
        "most_consistent_month": "Insufficient History",
        "consistent_month_win_rate": None,
        "consistent_month_obs": 0,
        "monthly_series": [],
    }

