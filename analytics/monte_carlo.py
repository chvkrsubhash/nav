"""Vectorized Monte Carlo Investment Simulation (Historical Bootstrap & Geometric Brownian Motion)."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional, Sequence
import numpy as np

from analytics.returns import compute_annualization_factor, daily_returns

ALLOWED_PATHS = (1000, 5000, 10000)
MAX_SIM_YEARS = 40


def run_monte_carlo(
    dates: Sequence[date],
    adj_navs: Sequence[float],
    initial_investment: float,
    monthly_investment: float = 0.0,
    years: int = 10,
    num_paths: int = 1000,
    method: str = "gbm",
    target_value: Optional[float] = None,
    seed: Optional[int] = None,
) -> dict[str, Any]:
    """Run vectorized Monte Carlo simulation calibrated to historical NAV data.

    Monthly simulation steps (12 steps/year) keep memory bounded even at 10,000 paths x 40 years.
    - Method A ('bootstrap'): samples historical monthly-equivalent log/simple returns with replacement.
    - Method B ('gbm'): S(t+dt) = S(t) * exp((mu - sigma^2 / 2) * dt + sigma * sqrt(dt) * Z),
      where mu is estimated as mean_log_return * ann_factor + 0.5 * sigma^2 so that
      (mu - sigma^2 / 2) equals the observed annualized mean log return (no double subtraction).
    """
    if initial_investment < 0 or monthly_investment < 0:
        raise ValueError("Investment amounts cannot be negative.")
    if initial_investment <= 0 and monthly_investment <= 0:
        raise ValueError("Provide a positive initial investment or monthly investment.")
    if years < 1 or years > MAX_SIM_YEARS:
        raise ValueError(f"Simulation duration must be between 1 and {MAX_SIM_YEARS} years.")
    if num_paths not in ALLOWED_PATHS:
        raise ValueError(f"Number of simulation paths must be one of {ALLOWED_PATHS}.")

    meth = (method or "gbm").lower()
    if meth not in ("gbm", "bootstrap"):
        raise ValueError("Methodology must be 'gbm' or 'bootstrap'.")

    clean_pairs = [
        (d, float(n))
        for d, n in zip(dates, adj_navs)
        if d is not None and n is not None and n > 0 and np.isfinite(n)
    ]
    if len(clean_pairs) < 20:
        raise ValueError("Insufficient historical calibration observations (minimum 20 required).")

    c_dates = [p[0] for p in clean_pairs]
    c_navs = np.array([p[1] for p in clean_pairs], dtype=np.float64)
    ann_factor = compute_annualization_factor(c_dates)
    simple_rets = daily_returns(c_navs)
    if simple_rets.size < 10:
        raise ValueError("Insufficient valid historical returns for calibration.")

    log_rets = np.log1p(simple_rets)
    step_std = float(np.std(log_rets, ddof=1)) if log_rets.size > 1 else 0.0
    sigma_ann = step_std * np.sqrt(ann_factor)
    mean_log_ann = float(np.mean(log_rets)) * ann_factor
    # Continuous drift mu = mean_log_ann + 0.5 * sigma^2 so (mu - 0.5*sigma^2) = mean_log_ann
    mu_ann = mean_log_ann + 0.5 * (sigma_ann ** 2)

    # Simulate at monthly time steps (dt = 1/12 year) for clean monthly contributions & bounded RAM
    steps = years * 12
    dt = 1.0 / 12.0
    rng = np.random.default_rng(seed)

    # Monthly growth factor matrix of shape (num_paths, steps)
    if meth == "gbm":
        z = rng.standard_normal((num_paths, steps))
        drift_term = (mu_ann - 0.5 * (sigma_ann ** 2)) * dt
        vol_term = sigma_ann * np.sqrt(dt) * z
        growth_factors = np.exp(drift_term + vol_term)
    else:
        # Compound historical returns to monthly-equivalent blocks (e.g. ~21 trading days per month)
        obs_per_month = max(1, round(ann_factor / 12))
        if obs_per_month > 1 and simple_rets.size >= obs_per_month * 3:
            usable = (simple_rets.size // obs_per_month) * obs_per_month
            blocks = (1.0 + simple_rets[:usable]).reshape(-1, obs_per_month)
            monthly_sample_pool = np.prod(blocks, axis=1)
        else:
            monthly_sample_pool = 1.0 + simple_rets
        idx = rng.integers(0, monthly_sample_pool.size, size=(num_paths, steps))
        growth_factors = monthly_sample_pool[idx]

    # Vectorized accumulation across steps (only `steps` iterations over `num_paths` vectors)
    paths = np.empty((num_paths, steps + 1), dtype=np.float64)
    paths[:, 0] = initial_investment
    invested_curve = np.empty(steps + 1, dtype=np.float64)
    invested_curve[0] = initial_investment

    for t in range(1, steps + 1):
        # Beginning-of-month contribution followed by monthly market growth
        paths[:, t] = (paths[:, t - 1] + monthly_investment) * growth_factors[:, t - 1]
        invested_curve[t] = invested_curve[t - 1] + monthly_investment

    total_invested = float(invested_curve[-1])
    final_vals = paths[:, -1]

    p5_band = np.percentile(paths, 5, axis=0)
    p25_band = np.percentile(paths, 25, axis=0)
    p50_band = np.percentile(paths, 50, axis=0)
    p75_band = np.percentile(paths, 75, axis=0)
    p95_band = np.percentile(paths, 95, axis=0)

    loss_freq = float(np.mean(final_vals < total_invested) * 100.0)
    target_freq = (
        float(np.mean(final_vals >= target_value) * 100.0)
        if target_value is not None and target_value > 0
        else None
    )

    # Sample up to 8 representative paths for subtle overlay
    sample_count = min(8, num_paths)
    sample_paths = [
        [round(float(x), 2) for x in paths[i]]
        for i in range(sample_count)
    ]

    # Final value & gain/loss histograms
    fv_counts, fv_edges = np.histogram(final_vals, bins=20)
    fv_bins = [f"₹{fv_edges[i]/1e5:.1f}L–{fv_edges[i+1]/1e5:.1f}L" for i in range(len(fv_counts))]

    gains = final_vals - total_invested
    gl_counts, gl_edges = np.histogram(gains, bins=20)
    gl_bins = [f"₹{gl_edges[i]/1e5:.1f}L" for i in range(len(gl_counts))]

    time_labels = [f"M{t}" if t % 12 != 0 else f"Yr {t // 12}" for t in range(steps + 1)]

    return {
        "summary": {
            "initial_investment": round(initial_investment, 2),
            "monthly_investment": round(monthly_investment, 2),
            "total_invested": round(total_invested, 2),
            "num_paths": num_paths,
            "years": years,
            "method": meth,
            "calibration_start": c_dates[0].isoformat(),
            "calibration_end": c_dates[-1].isoformat(),
            "calibration_obs": len(c_dates),
            "estimated_drift_pct": round(mu_ann * 100.0, 2),
            "estimated_volatility_pct": round(sigma_ann * 100.0, 2),
            "mean_final_value": round(float(np.mean(final_vals)), 2),
            "median_final_value": round(float(p50_band[-1]), 2),
            "p5_final_value": round(float(p5_band[-1]), 2),
            "p25_final_value": round(float(p25_band[-1]), 2),
            "p75_final_value": round(float(p75_band[-1]), 2),
            "p95_final_value": round(float(p95_band[-1]), 2),
            "loss_frequency_pct": round(loss_freq, 2),
            "target_value": round(target_value, 2) if target_value else None,
            "target_achievement_pct": round(target_freq, 2) if target_freq is not None else None,
            "seed": seed,
        },
        "fan_chart": {
            "labels": time_labels,
            "p5": [round(float(x), 2) for x in p5_band],
            "p25": [round(float(x), 2) for x in p25_band],
            "p50": [round(float(x), 2) for x in p50_band],
            "p75": [round(float(x), 2) for x in p75_band],
            "p95": [round(float(x), 2) for x in p95_band],
            "invested": [round(float(x), 2) for x in invested_curve],
            "sample_paths": sample_paths,
        },
        "final_histogram": {
            "bins": fv_bins,
            "counts": [int(c) for c in fv_counts],
        },
        "gain_histogram": {
            "bins": gl_bins,
            "counts": [int(c) for c in gl_counts],
        },
    }

