"""Risk and benchmark-relative statistical calculations."""

from __future__ import annotations

from typing import Optional
import numpy as np

from config import RISK_FREE_RATE_ANNUAL, TRADING_DAYS_PER_YEAR

MIN_OBS_FOR_RATIOS = 10


def _periodic_rf(annual_rf: float, annualization_factor: int) -> float:
    """Convert annual risk-free rate to periodic rate."""
    if annualization_factor <= 0:
        return 0.0
    return (1.0 + annual_rf) ** (1.0 / annualization_factor) - 1.0


def annualized_volatility(
    returns: np.ndarray,
    annualization_factor: int = TRADING_DAYS_PER_YEAR,
    min_obs: int = MIN_OBS_FOR_RATIOS,
) -> Optional[float]:
    """Compute Annualized Volatility = Sample Std Dev * sqrt(annualization_factor)."""
    if returns.size < min_obs:
        return None
    std = float(np.std(returns, ddof=1))
    if not np.isfinite(std):
        return None
    return float(std * np.sqrt(annualization_factor))


def sharpe_ratio(
    returns: np.ndarray,
    annual_rf: float = RISK_FREE_RATE_ANNUAL,
    annualization_factor: int = TRADING_DAYS_PER_YEAR,
    min_obs: int = MIN_OBS_FOR_RATIOS,
) -> Optional[float]:
    """Compute Sharpe Ratio = Annualized Mean Excess Return / Annualized Std Dev."""
    if returns.size < min_obs:
        return None
    ann_vol = annualized_volatility(returns, annualization_factor, min_obs)
    if ann_vol is None or ann_vol <= 1e-12:
        return None
    rf_per = _periodic_rf(annual_rf, annualization_factor)
    ann_excess = float(np.mean(returns - rf_per)) * annualization_factor
    return float(ann_excess / ann_vol)


def sortino_ratio(
    returns: np.ndarray,
    annual_rf: float = RISK_FREE_RATE_ANNUAL,
    annualization_factor: int = TRADING_DAYS_PER_YEAR,
    min_obs: int = MIN_OBS_FOR_RATIOS,
) -> Optional[float]:
    """Compute Sortino Ratio = Annualized Mean Excess Return / Annualized Downside Deviation."""
    if returns.size < min_obs:
        return None
    rf_per = _periodic_rf(annual_rf, annualization_factor)
    excess = returns - rf_per
    downside = np.minimum(0.0, excess)
    downside_dev = float(np.sqrt(np.mean(downside ** 2))) * np.sqrt(annualization_factor)
    if downside_dev <= 1e-12 or not np.isfinite(downside_dev):
        return None
    ann_excess = float(np.mean(excess)) * annualization_factor
    return float(ann_excess / downside_dev)


def beta_alpha_tracking_error(
    fund_returns: np.ndarray,
    ref_returns: np.ndarray,
    annual_rf: float = RISK_FREE_RATE_ANNUAL,
    annualization_factor: int = TRADING_DAYS_PER_YEAR,
    min_obs: int = MIN_OBS_FOR_RATIOS,
) -> dict[str, Optional[float]]:
    """Compute Beta, Alpha (annualized), and Tracking Error on aligned return series."""
    if fund_returns.size < min_obs or ref_returns.size != fund_returns.size:
        return {"beta": None, "alpha": None, "tracking_error": None}

    var_ref = float(np.var(ref_returns, ddof=1))
    if var_ref <= 1e-16 or not np.isfinite(var_ref):
        beta = None
        alpha = None
    else:
        cov = float(np.cov(fund_returns, ref_returns, ddof=1)[0, 1])
        beta = float(cov / var_ref)
        rf_per = _periodic_rf(annual_rf, annualization_factor)
        f_excess = fund_returns - rf_per
        r_excess = ref_returns - rf_per
        alpha_periodic = float(np.mean(f_excess) - beta * np.mean(r_excess))
        alpha = float(alpha_periodic * annualization_factor)

    diff = fund_returns - ref_returns
    te = float(np.std(diff, ddof=1) * np.sqrt(annualization_factor))
    if not np.isfinite(te):
        te = None

    return {"beta": beta, "alpha": alpha, "tracking_error": te}

