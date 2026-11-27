"""Automated tests for Historical SIP Performance & Monthly Investment Analysis."""

from datetime import date, timedelta
import pytest

from analytics.calculators import calculate_xirr
from analytics.sip_analysis import analyze_historical_sip, sip_rolling_consistency


def _daily_range(start: date, days: int, nav_fn):
    dates, navs = [], []
    for i in range(days):
        d = start + timedelta(days=i)
        dates.append(d)
        navs.append(nav_fn(i))
    return dates, navs


def test_constant_nav_sip():
    dates, navs = _daily_range(date(2023, 1, 1), 370, lambda i: 10.0)
    res = analyze_historical_sip(
        dates, navs, monthly_amount=1000.0,
        start_date=date(2023, 1, 1), end_date=date(2023, 12, 1),
        investment_day=1, step_up_pct=0.0,
    )
    s = res["summary"]
    assert s["installments"] == 12
    assert s["total_invested"] == 12000.0
    assert s["total_units"] == pytest.approx(1200.0, rel=1e-6)
    assert s["final_value"] == pytest.approx(12000.0, rel=1e-6)
    assert s["absolute_gain"] == pytest.approx(0.0, abs=1e-6)


def test_increasing_and_decreasing_nav_sip():
    dates, inc_navs = _daily_range(date(2023, 1, 1), 370, lambda i: 10.0 + i * 0.02)
    res_inc = analyze_historical_sip(
        dates, inc_navs, monthly_amount=1000.0,
        start_date=date(2023, 1, 1), end_date=date(2023, 12, 1),
    )
    assert res_inc["summary"]["absolute_gain"] > 0
    assert res_inc["summary"]["xirr"] > 0

    _, dec_navs = _daily_range(date(2023, 1, 1), 370, lambda i: 20.0 - i * 0.02)
    res_dec = analyze_historical_sip(
        dates, dec_navs, monthly_amount=1000.0,
        start_date=date(2023, 1, 1), end_date=date(2023, 12, 1),
    )
    assert res_dec["summary"]["absolute_gain"] < 0
    assert res_dec["summary"]["xirr"] < 0


def test_missing_dates_and_day_31_clamping():
    # Only 5th of each month available in Feb 2023 (28 days)
    dates = [date(2023, 1, 31), date(2023, 2, 28), date(2023, 3, 31)]
    navs = [10.0, 20.0, 25.0]
    res = analyze_historical_sip(
        dates, navs, monthly_amount=1000.0,
        start_date=date(2023, 1, 1), end_date=date(2023, 3, 31),
        investment_day=31,
    )
    assert res["summary"]["installments"] == 3
    assert res["transactions"][1]["scheduled_date"] == "2023-02-28"


def test_contribution_end_before_valuation_date_and_adjustments():
    dates, navs = _daily_range(date(2022, 1, 1), 730, lambda i: 10.0 + i * 0.01)
    res = analyze_historical_sip(
        dates, navs, monthly_amount=5000.0,
        start_date=date(2022, 1, 1), end_date=date(2022, 12, 1),
        valuation_date=date(2023, 12, 1), investment_day=1,
        has_adjustments=True,
    )
    s = res["summary"]
    assert s["installments"] == 12
    assert s["total_invested"] == 60000.0
    assert s["valuation_date"] == "2023-12-01"
    assert s["has_adjustments"] is True
    assert s["investment_days"] > s["contribution_days"]


def test_invalid_xirr_cash_flows():
    assert calculate_xirr([(date(2023, 1, 1), -1000.0), (date(2023, 2, 1), -1000.0)]) is None
    assert calculate_xirr([(date(2023, 1, 1), -1000.0)]) is None


def test_rolling_sip_consistency():
    dates, navs = _daily_range(date(2020, 1, 1), 1095, lambda i: 10.0 + i * 0.01)
    cons = sip_rolling_consistency(dates, navs, monthly_amount=1000.0, window_months=12)
    assert cons["valid_windows"] > 0
    assert cons["min_xirr"] <= cons["median_xirr"] <= cons["max_xirr"]
    assert cons["positive_pct"] == 100.0

