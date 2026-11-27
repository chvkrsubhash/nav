"""Historical SIP Performance, Monthly Investment Analysis & Rolling SIP Consistency Engine."""

from __future__ import annotations

import calendar
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date
from typing import Any, Optional, Sequence
import numpy as np

from analytics.calculators import calculate_xirr
from analytics.returns import downsample_series
from config import CHART_MAX_POINTS


def _scheduled_date(year: int, month: int, day: int) -> date:
    """Return scheduled contribution date, clamping to the last calendar day of the month."""
    max_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(max(1, int(day)), max_day))


def _iter_monthly_schedule(start_date: date, end_date: date, investment_day: int) -> list[date]:
    """Generate scheduled monthly dates within [start_date, end_date]."""
    if start_date > end_date:
        return []
    schedule: list[date] = []
    y, m = start_date.year, start_date.month
    while True:
        sched = _scheduled_date(y, m, investment_day)
        if sched > end_date:
            break
        if sched >= start_date:
            schedule.append(sched)
        m += 1
        if m > 12:
            m = 1
            y += 1
    return schedule


def analyze_historical_sip(
    dates: Sequence[date],
    adj_navs: Sequence[float],
    monthly_amount: float,
    start_date: date,
    end_date: date,
    valuation_date: Optional[date] = None,
    investment_day: int = 1,
    step_up_pct: float = 0.0,
    has_adjustments: bool = False,
) -> dict[str, Any]:
    """Simulate a historical monthly SIP with optional stop-date and later valuation date.

    - Never invents NAVs: finds the next available NAV >= scheduled date within [start_date, end_date].
    - Stops new contributions after end_date while valuing accumulated units through valuation_date.
    - Supports annual step-up percentage (step_up_pct >= 0, applied every 12 installments).
    """
    if monthly_amount <= 0:
        raise ValueError("Monthly investment amount must be positive.")
    if step_up_pct < 0:
        raise ValueError("Step-up percentage cannot be negative.")
    if not dates or len(dates) != len(adj_navs):
        raise ValueError("Insufficient historical NAV observations.")

    val_date = valuation_date or end_date
    if val_date < end_date:
        raise ValueError("Valuation date cannot be earlier than contribution end date.")

    # Filter valid positive observations up to val_date
    clean_pairs = [
        (d, float(n))
        for d, n in zip(dates, adj_navs)
        if d is not None and n is not None and n > 0 and np.isfinite(n) and d <= val_date
    ]
    if not clean_pairs:
        raise ValueError("No valid NAV observations found in the selected period.")

    nav_dates = [p[0] for p in clean_pairs]
    nav_vals = [p[1] for p in clean_pairs]

    schedule = _iter_monthly_schedule(start_date, end_date, investment_day)
    if not schedule:
        raise ValueError("No monthly contribution dates fall within the selected range.")

    transactions: list[dict[str, Any]] = []
    cash_flows: list[tuple[date, float]] = []
    cum_units = 0.0
    cum_invested = 0.0
    installment_no = 0
    used_tx_indices: dict[int, float] = defaultdict(float)

    for sched in schedule:
        idx = bisect_left(nav_dates, sched)
        if idx >= len(nav_dates):
            continue
        tx_date = nav_dates[idx]
        # Do not execute contributions outside [start_date, end_date]
        if tx_date > end_date:
            continue

        installment_no += 1
        year_step = (installment_no - 1) // 12
        amt = float(monthly_amount) * ((1.0 + step_up_pct / 100.0) ** year_step)
        tx_nav = nav_vals[idx]
        units = amt / tx_nav
        cum_units += units
        cum_invested += amt
        used_tx_indices[idx] += units

        val_at_tx = cum_units * tx_nav
        transactions.append(
            {
                "installment": installment_no,
                "scheduled_date": sched.isoformat(),
                "transaction_date": tx_date.isoformat(),
                "amount": round(amt, 2),
                "nav": round(tx_nav, 4),
                "units": round(units, 4),
                "cumulative_units": round(cum_units, 4),
                "cumulative_invested": round(cum_invested, 2),
                "investment_value": round(val_at_tx, 2),
                "unrealized_gain": round(val_at_tx - cum_invested, 2),
                "adjusted_unit_flag": has_adjustments,
            }
        )
        cash_flows.append((tx_date, -amt))

    if installment_no == 0 or cum_units <= 0:
        raise ValueError("No valid NAV observations available for any scheduled contribution date.")

    # Latest valuation NAV on or before val_date
    val_idx = bisect_right(nav_dates, val_date) - 1
    if val_idx < 0:
        raise ValueError("No valuation NAV available on or before valuation date.")
    actual_val_date = nav_dates[val_idx]
    latest_nav = nav_vals[val_idx]
    final_value = cum_units * latest_nav
    abs_gain = final_value - cum_invested
    total_return_pct = (abs_gain / cum_invested) * 100.0 if cum_invested > 0 else 0.0
    avg_acq_nav = cum_invested / cum_units

    # Final inflow for XIRR
    xirr_cfs = list(cash_flows) + [(actual_val_date, final_value)]
    xirr_val = calculate_xirr(xirr_cfs)

    # Best / worst individual installment outcome (valued at latest_nav)
    outcomes = []
    for tx in transactions:
        end_val_of_tx = tx["units"] * latest_nav
        ret_pct = ((latest_nav / tx["nav"]) - 1.0) * 100.0
        outcomes.append(
            {
                "transaction_date": tx["transaction_date"],
                "nav": tx["nav"],
                "return_pct": round(ret_pct, 2),
                "gain": round(end_val_of_tx - tx["amount"], 2),
            }
        )
    best_tx = max(outcomes, key=lambda x: x["return_pct"])
    worst_tx = min(outcomes, key=lambda x: x["return_pct"])

    # Daily/observation series from first contribution to actual_val_date
    first_tx_date = date.fromisoformat(transactions[0]["transaction_date"])
    start_obs_idx = bisect_left(nav_dates, first_tx_date)

    series_dates: list[date] = []
    series_invested: list[float] = []
    series_value: list[float] = []
    series_units: list[float] = []
    series_gain: list[float] = []

    running_units = 0.0
    running_inv = 0.0
    tx_by_idx: dict[int, tuple[float, float]] = defaultdict(lambda: (0.0, 0.0))
    for tx in transactions:
        td = date.fromisoformat(tx["transaction_date"])
        ti = bisect_left(nav_dates, td)
        prev_u, prev_a = tx_by_idx[ti]
        tx_by_idx[ti] = (prev_u + tx["units"], prev_a + tx["amount"])

    yearly_map: dict[int, dict[str, float]] = {}
    for i in range(start_obs_idx, val_idx + 1):
        if i in tx_by_idx:
            du, da = tx_by_idx[i]
            running_units += du
            running_inv += da
        val = running_units * nav_vals[i]
        gain = val - running_inv
        d = nav_dates[i]
        series_dates.append(d)
        series_invested.append(round(running_inv, 2))
        series_value.append(round(val, 2))
        series_units.append(round(running_units, 4))
        series_gain.append(round(gain, 2))
        yearly_map[d.year] = {
            "year": d.year,
            "invested": round(running_inv, 2),
            "value": round(val, 2),
            "gain": round(gain, 2),
        }

    ds_d, ds_inv = downsample_series(series_dates, series_invested, CHART_MAX_POINTS)
    _, ds_val = downsample_series(series_dates, series_value, CHART_MAX_POINTS)
    _, ds_units = downsample_series(series_dates, series_units, CHART_MAX_POINTS)
    _, ds_gain = downsample_series(series_dates, series_gain, CHART_MAX_POINTS)

    contrib_days = (date.fromisoformat(transactions[-1]["transaction_date"]) - first_tx_date).days
    invest_days = (actual_val_date - first_tx_date).days

    return {
        "summary": {
            "monthly_amount": round(monthly_amount, 2),
            "installments": installment_no,
            "total_invested": round(cum_invested, 2),
            "total_units": round(cum_units, 4),
            "avg_acquisition_nav": round(avg_acq_nav, 4),
            "latest_nav": round(latest_nav, 4),
            "final_value": round(final_value, 2),
            "absolute_gain": round(abs_gain, 2),
            "total_return_pct": round(total_return_pct, 2),
            "xirr": round(xirr_val * 100.0, 2) if xirr_val is not None else None,
            "best_outcome": best_tx,
            "worst_outcome": worst_tx,
            "contribution_days": contrib_days,
            "contribution_years": round(contrib_days / 365.25, 2),
            "investment_days": invest_days,
            "investment_years": round(invest_days / 365.25, 2),
            "first_tx_date": transactions[0]["transaction_date"],
            "last_tx_date": transactions[-1]["transaction_date"],
            "valuation_date": actual_val_date.isoformat(),
            "has_adjustments": has_adjustments,
        },
        "charts": {
            "dates": ds_d,
            "invested": [round(float(x), 2) for x in ds_inv],
            "value": [round(float(x), 2) for x in ds_val],
            "units": [round(float(x), 4) for x in ds_units],
            "gain": [round(float(x), 2) for x in ds_gain],
            "yearly": [yearly_map[y] for y in sorted(yearly_map.keys())],
        },
        "transactions": transactions,
    }


def sip_rolling_consistency(
    dates: Sequence[date],
    adj_navs: Sequence[float],
    monthly_amount: float,
    window_months: int,
    investment_day: int = 1,
    max_windows: int = 120,
) -> dict[str, Any]:
    """Compute historical rolling SIP XIRR distribution across eligible start months."""
    if window_months < 6 or len(dates) < 30:
        return {"valid_windows": 0}

    clean_pairs = [
        (d, float(n))
        for d, n in zip(dates, adj_navs)
        if d is not None and n is not None and n > 0 and np.isfinite(n)
    ]
    if len(clean_pairs) < 30:
        return {"valid_windows": 0}

    nav_dates = [p[0] for p in clean_pairs]
    nav_vals = [p[1] for p in clean_pairs]
    first_d, last_d = nav_dates[0], nav_dates[-1]

    # Build candidate monthly start dates
    starts: list[date] = []
    y, m = first_d.year, first_d.month
    while True:
        sd = _scheduled_date(y, m, investment_day)
        # End date is window_months - 1 months later
        tot_m = (y * 12 + (m - 1)) + (window_months - 1)
        ey, em = tot_m // 12, (tot_m % 12) + 1
        ed = _scheduled_date(ey, em, investment_day)
        if ed > last_d:
            break
        if sd >= first_d:
            starts.append(sd)
        m += 1
        if m > 12:
            m = 1
            y += 1

    if not starts:
        return {"valid_windows": 0}

    # Subsample evenly if exceeding max_windows for bounded runtime
    if len(starts) > max_windows:
        step = len(starts) / max_windows
        starts = [starts[int(i * step)] for i in range(max_windows)]

    xirrs: list[float] = []
    pos_count = 0
    for sd in starts:
        tot_m = (sd.year * 12 + (sd.month - 1)) + (window_months - 1)
        ed = _scheduled_date(tot_m // 12, (tot_m % 12) + 1, investment_day)
        sched = _iter_monthly_schedule(sd, ed, investment_day)
        cfs: list[tuple[date, float]] = []
        units = 0.0
        inv = 0.0
        for s_dt in sched:
            idx = bisect_left(nav_dates, s_dt)
            if idx < len(nav_dates) and nav_dates[idx] <= ed:
                units += monthly_amount / nav_vals[idx]
                inv += monthly_amount
                cfs.append((nav_dates[idx], -monthly_amount))
        if len(cfs) < max(6, window_months // 2) or units <= 0:
            continue
        v_idx = bisect_right(nav_dates, ed) - 1
        if v_idx < 0:
            continue
        fv = units * nav_vals[v_idx]
        if fv > inv:
            pos_count += 1
        xr = calculate_xirr(cfs + [(nav_dates[v_idx], fv)])
        if xr is not None and -0.95 < xr < 5.0:
            xirrs.append(round(xr * 100.0, 2))

    if not xirrs:
        return {"valid_windows": 0}

    arr = np.asarray(xirrs, dtype=np.float64)
    hist_counts, hist_edges = np.histogram(arr, bins=min(15, max(5, len(arr) // 4)))
    bins = [f"{hist_edges[i]:.1f}% to {hist_edges[i+1]:.1f}%" for i in range(len(hist_counts))]

    return {
        "valid_windows": len(xirrs),
        "window_months": window_months,
        "min_xirr": round(float(np.min(arr)), 2),
        "max_xirr": round(float(np.max(arr)), 2),
        "avg_xirr": round(float(np.mean(arr)), 2),
        "median_xirr": round(float(np.median(arr)), 2),
        "positive_pct": round((pos_count / len(xirrs)) * 100.0, 2),
        "histogram": {"bins": bins, "counts": [int(c) for c in hist_counts]},
    }

