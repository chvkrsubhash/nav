"""Unit tests for monthly performance and calendar-month consistency."""

from datetime import date
import pytest

from analytics.seasonality import monthly_performance_metrics


def test_monthly_consistency_and_insufficient_history():
    # Build 3.5 years of month-end data
    dates = []
    navs = []
    val = 100.0
    for yr in range(2020, 2024):
        for m in range(1, 13):
            if yr == 2023 and m > 6:
                break
            d = date(yr, m, 28)
            # Make March always positive, July negative
            if m == 3:
                val *= 1.05
            elif m == 7:
                val *= 0.97
            else:
                val *= 1.01
            dates.append(d)
            navs.append(val)

    res = monthly_performance_metrics(dates, navs)
    assert res["total_valid_months"] > 30
    assert res["winning_months_pct"] is not None
    assert res["best_month"] != "Insufficient History"
    assert res["most_consistent_month"] != "Insufficient History"
    assert res["consistent_month_win_rate"] == pytest.approx(100.0)


def test_insufficient_history_for_consistency():
    dates = [date(2023, 1, 31), date(2023, 2, 28), date(2023, 3, 31)]
    navs = [100.0, 105.0, 102.0]
    res = monthly_performance_metrics(dates, navs)
    assert res["most_consistent_month"] == "Insufficient History"
    assert res["consistent_month_win_rate"] is None

