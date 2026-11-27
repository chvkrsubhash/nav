"""Market cycle detection and drawdown phase analysis using analytical thresholds."""

from __future__ import annotations

from datetime import date
from typing import Sequence
import numpy as np

from analytics.drawdown import compute_drawdown_series
from analytics.returns import total_return

CORRECTION_THRESHOLD = -0.10  # >= 10% decline from previous peak
BEAR_THRESHOLD = -0.20        # >= 20% decline from previous peak
BULL_THRESHOLD = 0.20         # >= 20% rise from an identified trough


def analyze_market_cycles(dates: Sequence[date], navs: Sequence[float]) -> dict:
    """Detect Bull, Bear, and Correction phases and compute underwater/recovery metrics.

    Thresholds are analytical conventions:
    - Correction: decline >= 10% and < 20% from a previous peak
    - Bear Phase: decline >= 20% from a previous peak
    - Bull Phase: rise >= 20% from an identified trough
    """
    n = len(dates)
    arr = np.asarray(navs, dtype=np.float64)
    if n < 2 or arr.size != n:
        return {
            "cycles": [],
            "phases": [],
            "underwater_dates": [],
            "underwater_values": [],
            "time_below_peak_pct": None,
            "summary": {},
        }

    dd_series = compute_drawdown_series(arr)
    time_below_peak_pct = float(np.mean(dd_series < -1e-9) * 100.0)

    # Identify peak-to-trough-to-recovery drawdown episodes (>= 10% decline)
    cycles: list[dict] = []
    peak_idx = 0
    peak_val = float(arr[0])

    i = 1
    while i < n:
        val = float(arr[i])
        if val >= peak_val:
            peak_idx = i
            peak_val = val
            i += 1
            continue

        # Check if we enter at least a 10% drawdown from peak_val
        trough_idx = i
        trough_val = val
        recovered_idx = None

        j = i + 1
        while j < n:
            vj = float(arr[j])
            if vj < trough_val:
                trough_val = vj
                trough_idx = j
            if vj >= peak_val - 1e-12:
                recovered_idx = j
                break
            j += 1

        max_decline = (trough_val / peak_val) - 1.0
        if max_decline <= CORRECTION_THRESHOLD:
            cycle_type = "Bear Phase" if max_decline <= BEAR_THRESHOLD else "Correction"
            if recovered_idx is not None:
                rec_date = dates[recovered_idx]
                rec_days = (rec_date - dates[trough_idx]).days
                total_days = (rec_date - dates[peak_idx]).days
                end_val = float(arr[recovered_idx])
                rec_status = "Recovered"
                next_i = recovered_idx
            else:
                rec_date = None
                rec_days = None
                total_days = (dates[-1] - dates[peak_idx]).days
                end_val = float(arr[-1])
                rec_status = "Ongoing"
                next_i = n

            cycle_ret = total_return(peak_val, end_val)
            cycles.append(
                {
                    "cycle_type": cycle_type,
                    "start_date": dates[peak_idx].isoformat(),
                    "peak_date": dates[peak_idx].isoformat(),
                    "trough_date": dates[trough_idx].isoformat(),
                    "recovery_date": rec_date.isoformat() if rec_date else None,
                    "end_date": rec_date.isoformat() if rec_date else dates[-1].isoformat(),
                    "peak_nav": peak_val,
                    "trough_nav": trough_val,
                    "max_decline": max_decline,
                    "recovery_days": rec_days,
                    "total_duration_days": total_days,
                    "cycle_return": cycle_ret,
                    "recovery_status": rec_status,
                }
            )
            if recovered_idx is not None:
                peak_idx = recovered_idx
                peak_val = float(arr[recovered_idx])
                i = next_i + 1
            else:
                break
        else:
            # Drawdown was < 10% before recovering or ending
            if recovered_idx is not None:
                peak_idx = recovered_idx
                peak_val = float(arr[recovered_idx])
                i = recovered_idx + 1
            else:
                break

    # Identify Bull phases (>= 20% rise from trough before a >= 20% decline)
    phases: list[dict] = []
    # Build alternating Bull / Bear-or-Correction shading segments for chart
    if not cycles:
        overall_ret = total_return(float(arr[0]), float(arr[-1]))
        if overall_ret is not None and overall_ret >= BULL_THRESHOLD:
            phases.append(
                {
                    "phase_type": "Bull Phase",
                    "start_date": dates[0].isoformat(),
                    "end_date": dates[-1].isoformat(),
                    "return": overall_ret,
                    "status": "Ongoing",
                }
            )
    else:
        cursor_date = dates[0]
        cursor_val = float(arr[0])
        for c in cycles:
            p_date = date.fromisoformat(c["peak_date"])
            if p_date > cursor_date:
                bull_ret = total_return(cursor_val, c["peak_nav"])
                if bull_ret is not None and bull_ret >= BULL_THRESHOLD:
                    phases.append(
                        {
                            "phase_type": "Bull Phase",
                            "start_date": cursor_date.isoformat(),
                            "end_date": c["peak_date"],
                            "return": bull_ret,
                            "status": "Completed",
                        }
                    )
            phases.append(
                {
                    "phase_type": c["cycle_type"],
                    "start_date": c["peak_date"],
                    "end_date": c["trough_date"],
                    "return": c["max_decline"],
                    "status": "Completed" if c["recovery_status"] == "Recovered" else "Ongoing",
                }
            )
            cursor_date = date.fromisoformat(c["trough_date"])
            cursor_val = c["trough_nav"]

        if cursor_date < dates[-1]:
            tail_ret = total_return(cursor_val, float(arr[-1]))
            if tail_ret is not None and tail_ret >= BULL_THRESHOLD:
                phases.append(
                    {
                        "phase_type": "Bull Phase",
                        "start_date": cursor_date.isoformat(),
                        "end_date": dates[-1].isoformat(),
                        "return": tail_ret,
                        "status": "Ongoing",
                    }
                )

    bear_count = sum(1 for c in cycles if c["cycle_type"] == "Bear Phase")
    corr_count = sum(1 for c in cycles if c["cycle_type"] == "Correction")
    bull_count = sum(1 for p in phases if p["phase_type"] == "Bull Phase")
    worst_decline = min((c["max_decline"] for c in cycles), default=float(np.min(dd_series)))

    return {
        "cycles": cycles,
        "phases": phases,
        "underwater_dates": [d.isoformat() for d in dates],
        "underwater_values": [float(v) for v in dd_series],
        "time_below_peak_pct": time_below_peak_pct,
        "summary": {
            "bear_phases": bear_count,
            "corrections": corr_count,
            "bull_phases": bull_count,
            "worst_decline": worst_decline,
            "time_below_peak_pct": time_below_peak_pct,
        },
    }

