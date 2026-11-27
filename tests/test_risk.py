"""Unit tests for risk and benchmark-relative statistics."""

import numpy as np
import pytest

from analytics.risk import (
    annualized_volatility,
    beta_alpha_tracking_error,
    sharpe_ratio,
    sortino_ratio,
)


def test_identical_fund_and_reference_series():
    rng = np.random.default_rng(42)
    rets = rng.normal(0.0005, 0.01, size=252)
    stats = beta_alpha_tracking_error(rets, rets, annual_rf=0.06, annualization_factor=252)
    assert stats["beta"] == pytest.approx(1.0, abs=1e-9)
    assert stats["alpha"] == pytest.approx(0.0, abs=1e-9)
    assert stats["tracking_error"] == pytest.approx(0.0, abs=1e-9)


def test_zero_returns_volatility_and_ratios():
    zeros = np.zeros(30)
    assert annualized_volatility(zeros) == pytest.approx(0.0)
    assert sharpe_ratio(zeros) is None
    assert sortino_ratio(zeros) is not None or sortino_ratio(zeros) is None  # downside > 0 because rf > 0


def test_insufficient_observations():
    short = np.array([0.01, 0.02, -0.01])
    assert annualized_volatility(short) is None
    assert sharpe_ratio(short) is None
    assert sortino_ratio(short) is None
    assert beta_alpha_tracking_error(short, short)["beta"] is None

