"""Unit tests for SIP, Lump Sum, SWP calculators and XIRR."""

from datetime import date
import pytest

from analytics.calculators import (
    calculate_xirr,
    lumpsum_hypothetical,
    sip_historical,
    sip_hypothetical,
    swp_historical,
    swp_hypothetical,
)


def test_zero_interest_calculators():
    sip = sip_hypothetical(1000.0, 2, 0.0)
    assert sip["total_invested"] == pytest.approx(24000.0)
    assert sip["estimated_value"] == pytest.approx(24000.0)
    assert sip["estimated_gain"] == pytest.approx(0.0)

    ls = lumpsum_hypothetical(10000.0, 3, 0.0)
    assert ls["estimated_value"] == pytest.approx(10000.0)
    assert ls["estimated_gain"] == pytest.approx(0.0)


def test_swp_depletion():
    swp = swp_hypothetical(10000.0, 2000.0, 1, 0.0)
    assert swp["remaining_value"] == pytest.approx(0.0)
    assert swp["total_withdrawals"] == pytest.approx(10000.0)
    assert swp["depletion_month"] == 5


def test_xirr_valid_and_invalid():
    cfs = [(date(2023, 1, 1), -10000.0), (date(2024, 1, 1), 11000.0)]
    rate = calculate_xirr(cfs)
    assert rate is not None
    assert rate == pytest.approx(0.10, abs=1e-3)

    # All negative cash flows -> None
    assert calculate_xirr([(date(2023, 1, 1), -1000.0), (date(2024, 1, 1), -1000.0)]) is None


def test_historical_sip_and_swp():
    dates = [date(2023, 1, 2), date(2023, 2, 2), date(2023, 3, 2), date(2023, 4, 2)]
    navs = [10.0, 12.5, 10.0, 20.0]
    sip = sip_historical(dates, navs, date(2023, 1, 1), date(2023, 4, 2), 1000.0)
    assert sip["total_invested"] == pytest.approx(4000.0)
    assert sip["remaining_units"] > 0
    assert sip["xirr"] is not None

    swp = swp_historical(dates, navs, date(2023, 1, 1), date(2023, 4, 2), 1000.0, 600.0)
    assert swp["total_withdrawals"] > 0
    assert swp["remaining_units"] >= 0

