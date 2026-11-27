"""Automated tests for Monthly Seasonality Analysis."""

from datetime import date
import pytest

from analytics.monthly_seasonality import analyze_monthly_seasonality


def test_month_end_incomplete_exclusion_and_streaks():
    # Completed month-ends from Dec 2022 through Jun 2023, plus incomplete Jul 5 2023
    dates = [
        date(2022, 12, 30),
        date(2023, 1, 31),
        date(2023, 2, 28),
        date(2023, 3, 31),
        date(2023, 4, 28),
        date(2023, 5, 31),
        date(2023, 6, 30),
        date(2023, 7, 5),  # incomplete month -> must be excluded
    ]
    navs = [100.0, 110.0, 121.0, 115.0, 110.0, 105.0, 115.5, 200.0]
    res = analyze_monthly_seasonality(dates, navs)
    s = res["summary"]

    assert s["total_observations"] == 6  # Jan..Jun 2023 (Jul excluded)
    assert s["best_month_year"] in ("Jan 2023", "Feb 2023", "Jun 2023")
    assert s["longest_positive_streak"] == 2  # Jan, Feb
    assert s["longest_negative_streak"] == 3  # Mar, Apr, May
    # < 3 observations per calendar month -> Insufficient History
    assert s["most_consistent_month"] == "Insufficient History"


def test_missing_month_interrupts_streak_and_min_obs_tiebreak():
    # Create 3+ years of Jan (all +), Feb (all +), skip Mar in 2022 to test streak break
    dates = []
    navs = []
    val = 100.0
    for yr in (2021, 2022, 2023):
        for m in (1, 2, 3, 4, 12):
            if yr == 2022 and m == 3:
                continue  # missing month!
            if yr == 2023 and m == 12:
                continue
            d = date(yr, m, 28)
            val *= 1.02
            dates.append(d)
            navs.append(val)
    # Also Dec 2020 baseline
    dates.insert(0, date(2020, 12, 31))
    navs.insert(0, 98.0)

    res = analyze_monthly_seasonality(dates, navs)
    # 2021 has Jan..Apr (4 consecutive), 2022 Mar is missing so Apr 2022 has no prior month
    assert res["summary"]["longest_positive_streak"] == 4
    # Jan has 3 obs (100% win), Feb has 3 obs (100% win) -> calendar tiebreak selects January
    assert res["summary"]["most_consistent_month"] == "January"

