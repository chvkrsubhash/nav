"""Unit tests for return calculations, CAGR, calendar-year returns, and safeguards."""

from datetime import date, timedelta
import numpy as np
import pytest

from analytics.returns import (
    cagr,
    calendar_year_returns,
    compute_annualization_factor,
    daily_returns,
    excess_return,
    final_investment_value,
    gain_loss,
    simple_annualized_return,
    total_return,
)


def test_total_return_positive_negative_zero():
    assert total_return(100.0, 125.0) == pytest.approx(0.25)
    assert total_return(100.0, 80.0) == pytest.approx(-0.20)
    assert total_return(100.0, 100.0) == pytest.approx(0.0)


def test_total_return_invalid_inputs():
    assert total_return(0.0, 100.0) is None
    assert total_return(-10.0, 100.0) is None
    assert total_return(None, 100.0) is None
    assert total_return(100.0, None) is None


def test_final_value_and_gain_loss():
    fv = final_investment_value(10000.0, 50.0, 75.0)
    assert fv == pytest.approx(15000.0)
    assert gain_loss(fv, 10000.0) == pytest.approx(5000.0)


def test_cagr_requires_at_least_365_days():
    assert cagr(100.0, 110.0, 364) is None
    val = cagr(100.0, 121.0, 731)  # ~2 years
    assert val is not None
    assert val == pytest.approx(0.10, abs=1e-3)


def test_simple_annualized_return():
    tot = total_return(100.0, 150.0)
    sar = simple_annualized_return(tot, 730)
    assert sar is not None
    assert sar == pytest.approx(0.25, abs=1e-3)


def test_daily_returns_and_annualization_factor():
    dates = [date(2023, 1, 2) + timedelta(days=i) for i in range(10)]
    assert compute_annualization_factor(dates) == 252

    weekly = [date(2023, 1, 2) + timedelta(days=7 * i) for i in range(10)]
    assert compute_annualization_factor(weekly) == 52

    monthly = [date(2023, i, 28) for i in range(1, 10)]
    assert compute_annualization_factor(monthly) == 12

    rets = daily_returns([100.0, 110.0, 99.0])
    assert np.allclose(rets, [0.10, -0.10])


def test_excess_return():
    assert excess_return(0.15, 0.10) == pytest.approx(0.05)
    assert excess_return(None, 0.10) is None


def test_calendar_year_returns_and_incomplete_year():
    dates = [
        date(2021, 12, 31),
        date(2022, 12, 30),
        date(2023, 12, 29),
        date(2024, 6, 15),
    ]
    navs = [100.0, 110.0, 132.0, 145.2]
    res = calendar_year_returns(dates, navs, latest_dataset_year=2024)
    assert len(res) == 3
    assert res[0]["year"] == 2022 and not res[0]["is_ytd"]
    assert res[0]["return"] == pytest.approx(0.10)
    assert res[1]["year"] == 2023 and not res[1]["is_ytd"]
    assert res[1]["return"] == pytest.approx(0.20)
    assert res[2]["year"] == 2024 and res[2]["is_ytd"]
    assert res[2]["return"] == pytest.approx(0.10)

