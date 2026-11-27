"""Fund Correlation Matrix, Rolling Correlation & Pairwise Return Alignment Engine."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional, Sequence
import numpy as np

from analytics.returns import downsample_series
from config import CHART_MAX_POINTS


def _average_ranks(arr: np.ndarray) -> np.ndarray:
    """Compute 1-based average ranks with proper handling of tied values."""
    n = arr.size
    order = np.argsort(arr, kind="mergesort")
    sorted_vals = arr[order]
    ranks = np.empty(n, dtype=np.float64)
    i = 0
    while i < n:
        j = i + 1
        while j < n and sorted_vals[j] == sorted_vals[i]:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        ranks[order[i:j]] = avg_rank
        i = j
    return ranks

MIN_PAIRED_SAMPLES = {
    "daily": 10,
    "weekly": 6,
    "monthly": 4,
}


def _resample_navs(
    dates: Sequence[date],
    navs: Sequence[float],
    frequency: str,
) -> dict[Any, tuple[date, float]]:
    """Group NAV observations by period key without forward-filling missing observations."""
    freq = (frequency or "daily").lower()
    out: dict[Any, tuple[date, float]] = {}
    for d, n in zip(dates, navs):
        if d is None or n is None or n <= 0 or not np.isfinite(n):
            continue
        if freq == "daily":
            key: Any = d
        elif freq == "weekly":
            iso = d.isocalendar()
            key = (iso.year, iso.week)
        elif freq == "monthly":
            key = (d.year, d.month)
        else:
            raise ValueError(f"Unsupported frequency: {frequency}")
        if key not in out or d > out[key][0]:
            out[key] = (d, float(n))
    return out


def _period_returns_map(
    dates: Sequence[date],
    navs: Sequence[float],
    frequency: str,
) -> dict[Any, tuple[date, float]]:
    """Compute consecutive periodic simple returns keyed by period without forward-filling."""
    grouped = _resample_navs(dates, navs, frequency)
    keys = sorted(grouped.keys())
    rets: dict[Any, tuple[date, float]] = {}
    freq = (frequency or "daily").lower()

    for i in range(1, len(keys)):
        k_prev, k_curr = keys[i - 1], keys[i]
        d_prev, n_prev = grouped[k_prev]
        d_curr, n_curr = grouped[k_curr]
        if freq == "monthly":
            if (k_curr[0] - k_prev[0]) * 12 + (k_curr[1] - k_prev[1]) != 1:
                continue
        elif freq == "weekly":
            if (d_curr - d_prev).days > 11:
                continue
        if n_prev > 0 and n_curr > 0:
            rets[k_curr] = (d_curr, (n_curr / n_prev) - 1.0)
    return rets


def compute_correlation(
    x: Sequence[float] | np.ndarray,
    y: Sequence[float] | np.ndarray,
    method: str = "pearson",
    min_samples: int = 4,
) -> Optional[float]:
    """Compute Pearson or Spearman correlation (with tied-rank handling).

    Returns None when sample size < min_samples or either series has zero variance.
    """
    ax = np.asarray(x, dtype=np.float64)
    ay = np.asarray(y, dtype=np.float64)
    valid = np.isfinite(ax) & np.isfinite(ay)
    ax, ay = ax[valid], ay[valid]
    if ax.size < min_samples:
        return None

    m = (method or "pearson").lower()
    if m == "spearman":
        ax = _average_ranks(ax)
        ay = _average_ranks(ay)
    elif m != "pearson":
        raise ValueError(f"Unsupported correlation method: {method}")

    dx = ax - np.mean(ax)
    dy = ay - np.mean(ay)
    sx = np.sqrt(np.sum(dx * dx))
    sy = np.sqrt(np.sum(dy * dy))
    if sx <= 1e-15 or sy <= 1e-15:
        return None

    corr = float(np.sum(dx * dy) / (sx * sy))
    return float(np.clip(corr, -1.0, 1.0))


def classify_correlation(r: Optional[float]) -> str:
    """Custom 7-tier analytical interpretation of correlation coefficients."""
    if r is None:
        return "Insufficient Data"
    if r >= 0.80:
        return "Very strong positive"
    if r >= 0.60:
        return "Strong positive"
    if r >= 0.30:
        return "Moderate positive"
    if r > -0.30:
        return "Weak linear relationship"
    if r >= -0.60:
        return "Moderate negative"
    if r >= -0.80:
        return "Strong negative"
    return "Very strong negative"


def analyze_fund_correlation(
    schemes: list[dict[str, Any]],
    frequency: str = "daily",
    method: str = "pearson",
    pair_indices: tuple[int, int] = (0, 1),
    rolling_window: Optional[int] = None,
) -> dict[str, Any]:
    """Compute pairwise correlation matrix, rolling correlation, scatter, and normalized growth.

    schemes: list of {"scheme_code", "scheme_name", "dates", "adj_navs", "is_reference"}
    """
    freq = (frequency or "daily").lower()
    meth = (method or "pearson").lower()
    min_req = MIN_PAIRED_SAMPLES.get(freq, 10)
    n = len(schemes)
    if n < 2:
        raise ValueError("Select at least two mutual fund schemes.")

    ret_maps = [_period_returns_map(s["dates"], s["adj_navs"], freq) for s in schemes]

    matrix: list[list[Optional[float]]] = [[None] * n for _ in range(n)]
    pair_counts: list[list[int]] = [[0] * n for _ in range(n)]
    pairwise_rows: list[dict[str, Any]] = []
    off_diag_corrs: list[tuple[int, int, float, int]] = []

    for i in range(n):
        matrix[i][i] = 1.0
        pair_counts[i][i] = len(ret_maps[i])
        for j in range(i + 1, n):
            common_keys = sorted(set(ret_maps[i].keys()) & set(ret_maps[j].keys()))
            cnt = len(common_keys)
            pair_counts[i][j] = cnt
            pair_counts[j][i] = cnt
            if cnt >= min_req:
                xi = [ret_maps[i][k][1] for k in common_keys]
                yj = [ret_maps[j][k][1] for k in common_keys]
                corr = compute_correlation(xi, yj, method=meth, min_samples=min_req)
            else:
                corr = None

            corr_r = round(corr, 2) if corr is not None else None
            matrix[i][j] = corr_r
            matrix[j][i] = corr_r
            if corr is not None:
                off_diag_corrs.append((i, j, corr, cnt))

            pairwise_rows.append(
                {
                    "fund_a": schemes[i]["scheme_name"],
                    "fund_b": schemes[j]["scheme_name"],
                    "correlation": corr_r,
                    "interpretation": classify_correlation(corr),
                    "paired_observations": cnt,
                    "start_date": ret_maps[i][common_keys[0]][0].isoformat() if common_keys else None,
                    "end_date": ret_maps[i][common_keys[-1]][0].isoformat() if common_keys else None,
                }
            )

    # Summary cards (excluding self-correlations)
    if off_diag_corrs:
        avg_corr = round(float(np.mean([x[2] for x in off_diag_corrs])), 2)
        hi = max(off_diag_corrs, key=lambda x: x[2])
        lo = min(off_diag_corrs, key=lambda x: x[2])
        strong_pos_count = sum(1 for x in off_diag_corrs if x[2] >= 0.60)
        neg_count = sum(1 for x in off_diag_corrs if x[2] < 0.0)
        highest_pair = {
            "label": f"{schemes[hi[0]]['scheme_name'][:28]} × {schemes[hi[1]]['scheme_name'][:28]}",
            "value": round(hi[2], 2),
        }
        lowest_pair = {
            "label": f"{schemes[lo[0]]['scheme_name'][:28]} × {schemes[lo[1]]['scheme_name'][:28]}",
            "value": round(lo[2], 2),
        }
    else:
        avg_corr = None
        strong_pos_count = 0
        neg_count = 0
        highest_pair = None
        lowest_pair = None

    # Common date coverage across ALL selected schemes
    nav_date_sets = [set(s["dates"]) for s in schemes]
    common_all_dates = sorted(set.intersection(*nav_date_sets)) if nav_date_sets else []
    common_start = common_all_dates[0].isoformat() if common_all_dates else None
    common_end = common_all_dates[-1].isoformat() if common_all_dates else None

    # Pair scatter + rolling correlation
    ia, ib = pair_indices
    ia = max(0, min(ia, n - 1))
    ib = max(0, min(ib, n - 1))
    if ia == ib and n > 1:
        ib = 1 if ia == 0 else 0

    pair_keys = sorted(set(ret_maps[ia].keys()) & set(ret_maps[ib].keys()))
    scatter_pts = [
        {
            "date": ret_maps[ia][k][0].isoformat(),
            "x": round(ret_maps[ia][k][1] * 100.0, 3),
            "y": round(ret_maps[ib][k][1] * 100.0, 3),
        }
        for k in pair_keys[-800:]
    ]

    default_win = {"daily": 60, "weekly": 26, "monthly": 12}.get(freq, 60)
    win = max(min_req, int(rolling_window or default_win))
    roll_dates: list[str] = []
    roll_vals: list[Optional[float]] = []
    if len(pair_keys) >= win:
        xs = [ret_maps[ia][k][1] for k in pair_keys]
        ys = [ret_maps[ib][k][1] for k in pair_keys]
        for idx in range(win - 1, len(pair_keys)):
            c_val = compute_correlation(xs[idx - win + 1 : idx + 1], ys[idx - win + 1 : idx + 1], method=meth, min_samples=min_req)
            roll_dates.append(ret_maps[ia][pair_keys[idx]][0].isoformat())
            roll_vals.append(round(c_val, 3) if c_val is not None else None)

    # Normalized ₹10,000 growth comparison on common dates
    growth_chart: list[dict[str, Any]] = []
    if len(common_all_dates) >= 2:
        for s in schemes:
            d_map = {d: float(v) for d, v in zip(s["dates"], s["adj_navs"]) if v > 0}
            vals = [d_map[d] for d in common_all_dates if d in d_map]
            if len(vals) == len(common_all_dates) and vals[0] > 0:
                g_vals = [10000.0 * (v / vals[0]) for v in vals]
                ds_d, ds_v = downsample_series(common_all_dates, g_vals, CHART_MAX_POINTS)
                growth_chart.append(
                    {
                        "name": s["scheme_name"],
                        "dates": ds_d,
                        "values": [round(float(x), 2) for x in ds_v],
                        "is_reference": bool(s.get("is_reference")),
                    }
                )

    return {
        "names": [s["scheme_name"] for s in schemes],
        "codes": [s["scheme_code"] for s in schemes],
        "matrix": matrix,
        "pair_counts": pair_counts,
        "pairwise_table": pairwise_rows,
        "summary": {
            "fund_count": n,
            "avg_correlation": avg_corr,
            "highest_pair": highest_pair,
            "lowest_pair": lowest_pair,
            "strong_positive_pairs": strong_pos_count,
            "negative_pairs": neg_count,
            "common_start": common_start,
            "common_end": common_end,
            "common_dates_count": len(common_all_dates),
            "frequency": freq,
            "method": meth,
            "min_samples": min_req,
        },
        "pair_scatter": {
            "fund_a": schemes[ia]["scheme_name"],
            "fund_b": schemes[ib]["scheme_name"],
            "points": scatter_pts,
        },
        "rolling_correlation": {
            "window": win,
            "dates": roll_dates,
            "values": roll_vals,
        },
        "growth_chart": growth_chart,
    }

