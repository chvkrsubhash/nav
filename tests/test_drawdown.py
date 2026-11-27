"""Unit tests for maximum drawdown and recovery period calculations."""

from datetime import date, timedelta
import pytest

from analytics.drawdown import drawdown_and_recovery, max_drawdown


def test_recovered_drawdown():
    dates = [date(2023, 1, 1) + timedelta(days=i * 10) for i in range(6)]
    navs = [100.0, 120.0, 90.0, 105.0, 120.0, 130.0]
    res = drawdown_and_recovery(dates, navs)
    assert res["max_drawdown"] == pytest.approx(-0.25)
    assert res["peak_date"] == dates[1]
    assert res["trough_date"] == dates[2]
    assert res["recovery_date"] == dates[4]
    assert res["recovery_days"] == 20
    assert res["status"] == "Recovered"


def test_unrecovered_drawdown():
    dates = [date(2023, 1, 1) + timedelta(days=i * 10) for i in range(4)]
    navs = [100.0, 120.0, 84.0, 110.0]
    res = drawdown_and_recovery(dates, navs)
    assert res["max_drawdown"] == pytest.approx(-0.30)
    assert res["recovery_date"] is None
    assert res["recovery_days"] is None
    assert res["status"] == "Not Recovered"


def test_no_drawdown():
    dates = [date(2023, 1, 1) + timedelta(days=i) for i in range(4)]
    navs = [100.0, 101.0, 102.0, 103.0]
    res = drawdown_and_recovery(dates, navs)
    assert res["max_drawdown"] == pytest.approx(0.0)
    assert res["status"] == "No Drawdown"
    assert max_drawdown(navs) == pytest.approx(0.0)

