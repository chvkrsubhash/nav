"""Return calculations, calendar-year returns, and chart downsampling utilities."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable, Optional, Sequence
import calendar
import numpy as np

from config import DAYS_PER_YEAR, MIN_CAGR_DAYS, TRADING_DAYS_PER_YEAR


def total_return(start_nav: Optional[float], end_nav: Optional[float]) -> Optional[float]:
    """Compute Total Return = (Ending NAV / Starting NAV) - 1."""
    if start_nav is None or end_nav is None:
        return None
    if start_nav <= 0 or end_nav <= 0 or not np.isfinite(start_nav) or not np.isfinite(end_nav):
        return None
    return float(end_nav / start_nav - 1.0)


def final_investment_value(
    initial_investment: float,
    start_nav: Optional[float],
    end_nav: Optional[float],
) -> Optional[float]:
    """Compute Final Investment Value = Initial Investment * (Ending NAV / Starting NAV)."""
    if initial_investment <= 0 or start_nav is None or end_nav is None:
        return None
    if start_nav <= 0 or end_nav <= 0 or not np.isfinite(start_nav) or not np.isfinite(end_nav):
        return None
    return float(initial_investment * (end_nav / start_nav))


def gain_loss(final_value: Optional[float], initial_investment: float) -> Optional[float]:
    """Compute Gain or Loss = Final Investment Value - Initial Investment."""
    if final_value is None or not np.isfinite(final_value):
        return None
    return float(final_value - initial_investment)


def cagr(
    start_nav: Optional[float],
    end_nav: Optional[float],
    actual_days: int,
) -> Optional[float]:
    """Compute CAGR = (End / Start)^(365.25 / Actual Days) - 1 for periods >= 365 days."""
    if actual_days < MIN_CAGR_DAYS:
        return None
    if start_nav is None or end_nav is None or start_nav <= 0 or end_nav <= 0:
        return None
    if not np.isfinite(start_nav) or not np.isfinite(end_nav):
        return None
    ratio = end_nav / start_nav
    try:
        return float(ratio ** (DAYS_PER_YEAR / actual_days) - 1.0)
    except (OverflowError, ZeroDivisionError, ValueError):
        return None


def simple_annualized_return(
    tot_return: Optional[float],
    actual_days: int,
) -> Optional[float]:
    """Compute Simple Annualized Return = Total Return / Actual Investment Years."""
    if tot_return is None or actual_days <= 0 or not np.isfinite(tot_return):
        return None
    years = actual_days / DAYS_PER_YEAR
    if years <= 0:
        return None
    return float(tot_return / years)


def excess_return(
    fund_total_return: Optional[float],
    ref_total_return: Optional[float],
) -> Optional[float]:
    """Compute Excess Return = Fund Total Return - Reference Fund Total Return."""
    if fund_total_return is None or ref_total_return is None:
        return None
    return float(fund_total_return - ref_total_return)


def daily_returns(navs: Sequence[float] | np.ndarray) -> np.ndarray:
    """Compute periodic simple returns: NAV[t] / NAV[t-1] - 1, filtering invalid steps."""
    arr = np.asarray(navs, dtype=np.float64)
    if arr.size < 2:
        return np.array([], dtype=np.float64)
    prev = arr[:-1]
    curr = arr[1:]
    valid = (prev > 0) & (curr > 0) & np.isfinite(prev) & np.isfinite(curr)
    if not np.any(valid):
        return np.array([], dtype=np.float64)
    return (curr[valid] / prev[valid]) - 1.0


def compute_annualization_factor(dates: Sequence[date]) -> int:
    """Infer annualization factor from median calendar-day gap between observations.

    Uses 252 for trading-day schedules, 52 for weekly, 26 for biweekly, 12 for monthly.
    """
    if len(dates) < 2:
        return TRADING_DAYS_PER_YEAR
    gaps = [
        (dates[i] - dates[i - 1]).days
        for i in range(1, len(dates))
        if (dates[i] - dates[i - 1]).days > 0
    ]
    if not gaps:
        return TRADING_DAYS_PER_YEAR
    median_gap = float(np.median(gaps))
    if median_gap <= 5:
        return TRADING_DAYS_PER_YEAR
    if median_gap <= 10:
        return 52
    if median_gap <= 20:
        return 26
    if median_gap <= 45:
        return 12
    return TRADING_DAYS_PER_YEAR


def _find_nav_near_boundary(
    dates: Sequence[date],
    navs: Sequence[float],
    target_date: date,
    max_lookback_days: int = 7,
) -> Optional[tuple[date, float]]:
    """Find the last valid NAV observation on or within max_lookback_days before target_date."""
    min_date = target_date - timedelta(days=max_lookback_days)
    best_idx = -1
    # Binary search for rightmost date <= target_date
    lo, hi = 0, len(dates) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if dates[mid] <= target_date:
            best_idx = mid
            lo = mid + 1
        else:
            hi = mid - 1
    while best_idx >= 0 and dates[best_idx] >= min_date:
        val = navs[best_idx]
        if val is not None and val > 0 and np.isfinite(val):
            return dates[best_idx], float(val)
        best_idx -= 1
    return None


def calendar_year_returns(
    dates: Sequence[date],
    navs: Sequence[float],
    latest_dataset_year: Optional[int] = None,
) -> list[dict]:
    """Compute calendar-year returns using last valid NAV within 7 days of year-end.

    Excludes incomplete periods from full-calendar-year comparisons and marks the
    current/latest incomplete calendar year as YTD.
    """
    if len(dates) < 2:
        return []

    first_year = dates[0].year
    last_date = dates[-1]
    last_year = last_date.year
    ref_current_year = latest_dataset_year or last_year

    results: list[dict] = []
    for yr in range(first_year + 1, last_year + 1):
        prev_year_end = date(yr - 1, 12, 31)
        prev_obs = _find_nav_near_boundary(dates, navs, prev_year_end, max_lookback_days=7)
        if prev_obs is None:
            continue

        curr_year_end = date(yr, 12, 31)
        is_ytd = False
        if yr == ref_current_year and last_date < date(yr, 12, 25):
            # Incomplete current calendar year -> use latest observation as YTD
            curr_obs = (last_date, float(navs[-1])) if navs[-1] > 0 else None
            is_ytd = True
        else:
            curr_obs = _find_nav_near_boundary(dates, navs, curr_year_end, max_lookback_days=7)
            if curr_obs is None and yr == last_year:
                # Latest year in series ended before Dec 25 -> treat as YTD if it's the active latest year
                if last_date.year == yr and (yr == ref_current_year):
                    curr_obs = (last_date, float(navs[-1])) if navs[-1] > 0 else None
                    is_ytd = True

        if curr_obs is None:
            continue

        ret = total_return(prev_obs[1], curr_obs[1])
        if ret is None:
            continue

        results.append(
            {
                "year": yr,
                "label": f"{yr} YTD" if is_ytd else str(yr),
                "is_ytd": is_ytd,
                "return": ret,
                "start_date": prev_obs[0].isoformat(),
                "end_date": curr_obs[0].isoformat(),
                "start_nav": prev_obs[1],
                "end_nav": curr_obs[1],
            }
        )

    return results


def downsample_series(
    dates: Sequence[str] | Sequence[date],
    values: Sequence[float],
    max_points: int = 1500,
) -> tuple[list[str], list[float]]:
    """Downsample a series for chart rendering only, preserving first and last points."""
    n = len(dates)
    if n <= max_points or max_points < 3:
        out_dates = [d.isoformat() if isinstance(d, date) else str(d) for d in dates]
        out_vals = [float(v) for v in values]
        return out_dates, out_vals

    indices = np.linspace(0, n - 1, max_points, dtype=int)
    # Deduplicate while preserving order
    unique_idx = np.unique(indices)
    out_dates = [
        dates[i].isoformat() if isinstance(dates[i], date) else str(dates[i])
        for i in unique_idx
    ]
    out_vals = [float(values[i]) for i in unique_idx]
    return out_dates, out_vals

