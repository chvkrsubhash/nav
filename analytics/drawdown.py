"""Drawdown and recovery period calculations using O(n) running-maximum algorithms."""

from __future__ import annotations

from datetime import date
from typing import Optional, Sequence
import numpy as np


def compute_drawdown_series(navs: Sequence[float] | np.ndarray) -> np.ndarray:
    """Compute underwater drawdown series: NAV / RunningPeak - 1."""
    arr = np.asarray(navs, dtype=np.float64)
    if arr.size == 0:
        return np.array([], dtype=np.float64)
    running_peak = np.maximum.accumulate(arr)
    with np.errstate(divide="ignore", invalid="ignore"):
        dd = np.where(running_peak > 0, (arr / running_peak) - 1.0, 0.0)
    return dd


def max_drawdown(navs: Sequence[float] | np.ndarray) -> Optional[float]:
    """Return the minimum (most negative) drawdown observed, or None if < 2 points."""
    arr = np.asarray(navs, dtype=np.float64)
    if arr.size < 2:
        return None
    dd = compute_drawdown_series(arr)
    mdd = float(np.min(dd))
    return mdd if np.isfinite(mdd) else None


def drawdown_and_recovery(dates: Sequence[date], navs: Sequence[float] | np.ndarray) -> dict:
    """Identify maximum drawdown, trough date, preceding peak, and recovery duration.

    Returns a dictionary with:
    - max_drawdown: float or None (negative or 0.0)
    - peak_date: date or None
    - peak_nav: float or None
    - trough_date: date or None
    - trough_nav: float or None
    - recovery_date: date or None
    - recovery_days: int or None
    - status: 'No Drawdown' | 'Recovered' | 'Not Recovered' | 'Unavailable'
    """
    arr = np.asarray(navs, dtype=np.float64)
    if len(dates) < 2 or arr.size < 2 or len(dates) != arr.size:
        return {
            "max_drawdown": None,
            "peak_date": None,
            "peak_nav": None,
            "trough_date": None,
            "trough_nav": None,
            "recovery_date": None,
            "recovery_days": None,
            "status": "Unavailable",
        }

    dd = compute_drawdown_series(arr)
    trough_idx = int(np.argmin(dd))
    mdd = float(dd[trough_idx])

    if mdd >= -1e-12:
        return {
            "max_drawdown": 0.0,
            "peak_date": dates[0],
            "peak_nav": float(arr[0]),
            "trough_date": None,
            "trough_nav": None,
            "recovery_date": None,
            "recovery_days": None,
            "status": "No Drawdown",
        }

    peak_idx = int(np.argmax(arr[: trough_idx + 1]))
    peak_nav = float(arr[peak_idx])
    peak_date = dates[peak_idx]
    trough_date = dates[trough_idx]
    trough_nav = float(arr[trough_idx])

    # Find first subsequent date where NAV >= peak_nav
    recovery_idx = None
    for idx in range(trough_idx + 1, len(arr)):
        if arr[idx] >= peak_nav - 1e-12:
            recovery_idx = idx
            break

    if recovery_idx is not None:
        recovery_date = dates[recovery_idx]
        recovery_days = (recovery_date - trough_date).days
        return {
            "max_drawdown": mdd,
            "peak_date": peak_date,
            "peak_nav": peak_nav,
            "trough_date": trough_date,
            "trough_nav": trough_nav,
            "recovery_date": recovery_date,
            "recovery_days": recovery_days,
            "status": "Recovered",
        }

    return {
        "max_drawdown": mdd,
        "peak_date": peak_date,
        "peak_nav": peak_nav,
        "trough_date": trough_date,
        "trough_nav": trough_nav,
        "recovery_date": None,
        "recovery_days": None,
        "status": "Not Recovered",
    }

