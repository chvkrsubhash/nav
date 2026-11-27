"""Unit tests for market cycle detection."""

from datetime import date, timedelta
import pytest

from analytics.market_cycles import analyze_market_cycles


def test_bear_and_correction_detection():
    dates = [date(2020, 1, 1) + timedelta(days=i * 30) for i in range(9)]
    # Peak 100 -> 75 (-25% Bear) -> recover 100 -> 120 -> 105 (-12.5% Correction) -> 125
    navs = [90.0, 100.0, 75.0, 90.0, 105.0, 120.0, 105.0, 115.0, 125.0]
    res = analyze_market_cycles(dates, navs)
    types = [c["cycle_type"] for c in res["cycles"]]
    assert "Bear Phase" in types
    assert "Correction" in types
    assert all(c["recovery_status"] == "Recovered" for c in res["cycles"])

