"""Automated tests for Fund Correlation Matrix."""

from datetime import date, timedelta
import pytest

from analytics.correlation import analyze_fund_correlation, compute_correlation


def test_pearson_identical_inverse_and_constant():
    x = [0.01, -0.02, 0.03, 0.015, -0.005, 0.02]
    assert compute_correlation(x, x, method="pearson", min_samples=4) == pytest.approx(1.0, abs=1e-9)
    assert compute_correlation(x, [-v for v in x], method="pearson", min_samples=4) == pytest.approx(-1.0, abs=1e-9)
    assert compute_correlation(x, [0.01] * len(x), method="pearson", min_samples=4) is None


def test_spearman_tied_ranks_and_insufficient_samples():
    x = [1.0, 2.0, 2.0, 4.0, 5.0]
    y = [10.0, 20.0, 20.0, 40.0, 50.0]
    assert compute_correlation(x, y, method="spearman", min_samples=4) == pytest.approx(1.0, abs=1e-9)
    assert compute_correlation([1.0, 2.0], [2.0, 4.0], method="pearson", min_samples=4) is None


def test_alignment_without_forward_fill():
    # Fund A has 12 days, Fund B skips day 3 & 4 -> aligned pairs shrink, no forward fill
    base = date(2024, 1, 1)
    d_a = [base + timedelta(days=i) for i in range(15)]
    n_a = [100.0 + i for i in range(15)]
    d_b = [base + timedelta(days=i) for i in range(15) if i not in (3, 4)]
    n_b = [50.0 + i * 0.5 for i in range(15) if i not in (3, 4)]

    res = analyze_fund_correlation([
        {"scheme_code": 1, "scheme_name": "Fund A", "dates": d_a, "adj_navs": n_a, "is_reference": False},
        {"scheme_code": 2, "scheme_name": "Fund B", "dates": d_b, "adj_navs": n_b, "is_reference": False},
    ], frequency="daily", method="pearson")
    assert res["pair_counts"][0][1] < 14
    assert res["matrix"][0][0] == 1.0
    assert res["summary"]["fund_count"] == 2

