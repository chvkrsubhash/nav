"""Automated tests for Monte Carlo Investment Simulation."""

from datetime import date, timedelta
import pytest

from analytics.monte_carlo import run_monte_carlo


def _sample_series(days: int = 120, step: float = 0.05):
    base = date(2023, 1, 1)
    return [base + timedelta(days=i) for i in range(days)], [100.0 + i * step for i in range(days)]


def test_monte_carlo_reproducibility_and_percentiles():
    dates, navs = _sample_series(150, 0.08)
    r1 = run_monte_carlo(dates, navs, initial_investment=100000, monthly_investment=5000, years=5, num_paths=1000, method="gbm", target_value=400000, seed=42)
    r2 = run_monte_carlo(dates, navs, initial_investment=100000, monthly_investment=5000, years=5, num_paths=1000, method="gbm", target_value=400000, seed=42)

    assert r1["summary"]["mean_final_value"] == r2["summary"]["mean_final_value"]
    assert r1["summary"]["median_final_value"] == r2["summary"]["median_final_value"]
    s = r1["summary"]
    assert s["total_invested"] == 100000 + 5000 * 60
    assert s["p5_final_value"] <= s["p25_final_value"] <= s["median_final_value"] <= s["p75_final_value"] <= s["p95_final_value"]
    assert 0.0 <= s["loss_frequency_pct"] <= 100.0
    assert 0.0 <= s["target_achievement_pct"] <= 100.0


def test_monte_carlo_zero_volatility_and_limits():
    dates, navs = _sample_series(60, 0.0)  # constant NAV -> zero volatility
    res = run_monte_carlo(dates, navs, initial_investment=50000, monthly_investment=0, years=3, num_paths=1000, method="gbm", seed=7)
    assert res["summary"]["estimated_volatility_pct"] == 0.0
    assert res["summary"]["median_final_value"] == pytest.approx(50000.0, rel=1e-6)
    assert res["summary"]["loss_frequency_pct"] == 0.0

    with pytest.raises(ValueError):
        run_monte_carlo(dates[:5], navs[:5], initial_investment=10000, years=5, num_paths=1000)

    with pytest.raises(ValueError):
        run_monte_carlo(dates, navs, initial_investment=10000, years=5, num_paths=99999)

