"""Investment calculators (SIP, Lump Sum, SWP) in hypothetical and historical NAV modes, plus XIRR."""

from __future__ import annotations

from datetime import date
from typing import Optional, Sequence
import numpy as np
from scipy.optimize import brentq

from analytics.returns import total_return


def _add_months(d: date, months: int) -> date:
    """Add calendar months to a date, clamping day to the target month's length."""
    import calendar

    total_months = (d.year * 12 + (d.month - 1)) + months
    year = total_months // 12
    month = (total_months % 12) + 1
    max_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(d.day, max_day))


def calculate_xirr(cash_flows: Sequence[tuple[date, float]]) -> Optional[float]:
    """Compute annualized XIRR using actual calendar-day differences and Brent root finding.

    cash_flows: sequence of (date, amount) where investments are negative and inflows positive.
    Returns None if cash flows lack both positive and negative values or fail to converge.
    """
    valid_cfs = [(d, float(amt)) for d, amt in cash_flows if abs(amt) > 1e-9]
    if len(valid_cfs) < 2:
        return None

    has_neg = any(amt < 0 for _, amt in valid_cfs)
    has_pos = any(amt > 0 for _, amt in valid_cfs)
    if not (has_neg and has_pos):
        return None

    valid_cfs.sort(key=lambda x: x[0])
    d0 = valid_cfs[0][0]
    days = np.array([(d - d0).days / 365.25 for d, _ in valid_cfs], dtype=np.float64)
    amounts = np.array([amt for _, amt in valid_cfs], dtype=np.float64)

    if np.all(days == 0):
        return None

    def npv(rate: float) -> float:
        if rate <= -1.0:
            return float("inf")
        return float(np.sum(amounts / ((1.0 + rate) ** days)))

    # Search for a sign-changing bracket
    brackets = [(-0.99, 0.5), (-0.99, 2.0), (-0.99, 10.0), (-0.999, 100.0), (-0.5, 0.5)]
    for lo, hi in brackets:
        try:
            f_lo = npv(lo)
            f_hi = npv(hi)
            if np.isfinite(f_lo) and np.isfinite(f_hi) and f_lo * f_hi <= 0:
                root = brentq(npv, lo, hi, xtol=1e-7, maxiter=200)
                if np.isfinite(root):
                    return float(root)
        except (ValueError, OverflowError, RuntimeError):
            continue
    return None


def sip_hypothetical(
    monthly_amount: float,
    years: int,
    expected_annual_return_pct: float,
    contribution_timing: str = "beginning",
) -> dict:
    """Hypothetical SIP calculator using effective monthly rate = (1 + r)^(1/12) - 1."""
    if monthly_amount <= 0 or years <= 0:
        raise ValueError("Monthly amount and duration must be positive.")

    r_annual = expected_annual_return_pct / 100.0
    if r_annual <= -1.0:
        raise ValueError("Expected annual return must be greater than -100%.")

    r_monthly = (1.0 + r_annual) ** (1.0 / 12.0) - 1.0 if r_annual != 0.0 else 0.0
    months = years * 12
    balance = 0.0
    invested = 0.0
    yearly_breakdown = []

    for m in range(1, months + 1):
        if contribution_timing == "beginning":
            balance += monthly_amount
            invested += monthly_amount
            balance *= 1.0 + r_monthly
        else:
            balance *= 1.0 + r_monthly
            balance += monthly_amount
            invested += monthly_amount

        if m % 12 == 0:
            yr = m // 12
            yearly_breakdown.append(
                {
                    "year": yr,
                    "invested": round(invested, 2),
                    "value": round(balance, 2),
                    "gain": round(balance - invested, 2),
                }
            )

    return {
        "mode": "hypothetical",
        "calculator": "SIP",
        "contribution_timing": contribution_timing,
        "monthly_amount": monthly_amount,
        "years": years,
        "expected_annual_return_pct": expected_annual_return_pct,
        "total_invested": round(invested, 2),
        "estimated_value": round(balance, 2),
        "estimated_gain": round(balance - invested, 2),
        "yearly_breakdown": yearly_breakdown,
    }


def lumpsum_hypothetical(
    principal: float,
    years: int,
    expected_annual_return_pct: float,
) -> dict:
    """Hypothetical Lump Sum calculator: FV = Principal * (1 + r)^Years."""
    if principal <= 0 or years <= 0:
        raise ValueError("Initial investment and duration must be positive.")

    r_annual = expected_annual_return_pct / 100.0
    if r_annual <= -1.0:
        raise ValueError("Expected annual return must be greater than -100%.")

    yearly_breakdown = []
    for yr in range(1, years + 1):
        val = principal * ((1.0 + r_annual) ** yr)
        yearly_breakdown.append(
            {
                "year": yr,
                "invested": round(principal, 2),
                "value": round(val, 2),
                "gain": round(val - principal, 2),
            }
        )

    final_val = yearly_breakdown[-1]["value"]
    gain = final_val - principal
    tot_ret_pct = (gain / principal) * 100.0

    return {
        "mode": "hypothetical",
        "calculator": "Lump Sum",
        "initial_investment": round(principal, 2),
        "years": years,
        "expected_annual_return_pct": expected_annual_return_pct,
        "estimated_value": round(final_val, 2),
        "estimated_gain": round(gain, 2),
        "total_return_pct": round(tot_ret_pct, 2),
        "yearly_breakdown": yearly_breakdown,
    }


def swp_hypothetical(
    initial_amount: float,
    monthly_withdrawal: float,
    years: int,
    expected_annual_return_pct: float,
) -> dict:
    """Hypothetical SWP calculator. Stops withdrawals if balance reaches zero."""
    if initial_amount <= 0 or monthly_withdrawal <= 0 or years <= 0:
        raise ValueError("Initial amount, monthly withdrawal, and duration must be positive.")

    r_annual = expected_annual_return_pct / 100.0
    if r_annual <= -1.0:
        raise ValueError("Expected annual return must be greater than -100%.")

    r_monthly = (1.0 + r_annual) ** (1.0 / 12.0) - 1.0 if r_annual != 0.0 else 0.0
    months = years * 12
    balance = float(initial_amount)
    total_withdrawn = 0.0
    depletion_month = None
    schedule = []

    for m in range(1, months + 1):
        if balance <= 0:
            if depletion_month is None:
                depletion_month = m - 1
            schedule.append(
                {
                    "month": m,
                    "opening_balance": 0.0,
                    "interest_earned": 0.0,
                    "withdrawal": 0.0,
                    "closing_balance": 0.0,
                }
            )
            continue

        opening = balance
        grown = opening * (1.0 + r_monthly)
        interest = grown - opening
        actual_withdrawal = min(monthly_withdrawal, grown)
        closing = max(0.0, grown - actual_withdrawal)
        total_withdrawn += actual_withdrawal
        balance = closing

        if balance <= 1e-6 and depletion_month is None:
            balance = 0.0
            closing = 0.0
            depletion_month = m

        schedule.append(
            {
                "month": m,
                "opening_balance": round(opening, 2),
                "interest_earned": round(interest, 2),
                "withdrawal": round(actual_withdrawal, 2),
                "closing_balance": round(closing, 2),
            }
        )

    net_gain_loss = (total_withdrawn + balance) - initial_amount
    return {
        "mode": "hypothetical",
        "calculator": "SWP",
        "initial_investment": round(initial_amount, 2),
        "monthly_withdrawal": round(monthly_withdrawal, 2),
        "years": years,
        "expected_annual_return_pct": expected_annual_return_pct,
        "total_withdrawals": round(total_withdrawn, 2),
        "remaining_value": round(balance, 2),
        "estimated_gain_loss": round(net_gain_loss, 2),
        "depletion_month": depletion_month,
        "schedule": schedule,
    }


def _find_next_valid_nav(
    dates: Sequence[date],
    navs: Sequence[float],
    target_date: date,
    end_date: date,
) -> Optional[tuple[date, float]]:
    """Find the first valid NAV observation on or after target_date up to end_date."""
    lo, hi = 0, len(dates) - 1
    ans = -1
    while lo <= hi:
        mid = (lo + hi) // 2
        if dates[mid] >= target_date:
            ans = mid
            hi = mid - 1
        else:
            lo = mid + 1
    if ans == -1:
        return None
    while ans < len(dates) and dates[ans] <= end_date:
        if navs[ans] is not None and navs[ans] > 0:
            return dates[ans], float(navs[ans])
        ans += 1
    return None


def sip_historical(
    dates: Sequence[date],
    navs: Sequence[float],
    start_date: date,
    end_date: date,
    monthly_amount: float,
) -> dict:
    """Historical NAV-based SIP simulation."""
    if monthly_amount <= 0 or not dates or start_date >= end_date:
        raise ValueError("Invalid SIP simulation parameters.")

    transactions = []
    cash_flows: list[tuple[date, float]] = []
    total_units = 0.0
    total_invested = 0.0

    step = 0
    while True:
        sched_date = _add_months(start_date, step)
        if sched_date > end_date:
            break
        obs = _find_next_valid_nav(dates, navs, sched_date, end_date)
        if obs is None:
            break
        tx_date, tx_nav = obs
        units = monthly_amount / tx_nav
        total_units += units
        total_invested += monthly_amount
        cash_flows.append((tx_date, -monthly_amount))
        transactions.append(
            {
                "scheduled_date": sched_date.isoformat(),
                "transaction_date": tx_date.isoformat(),
                "type": "SIP Purchase",
                "amount": round(monthly_amount, 2),
                "nav": round(tx_nav, 4),
                "units": round(units, 4),
                "cumulative_units": round(total_units, 4),
                "market_value": round(total_units * tx_nav, 2),
            }
        )
        step += 1

    if not transactions:
        raise ValueError("No valid NAV observations found in the selected date range.")

    final_date = dates[-1]
    final_nav = float(navs[-1])
    final_value = total_units * final_nav
    cash_flows.append((final_date, final_value))
    xirr_val = calculate_xirr(cash_flows)
    gain = final_value - total_invested
    tot_ret = (gain / total_invested) if total_invested > 0 else None

    return {
        "mode": "historical",
        "calculator": "SIP",
        "total_invested": round(total_invested, 2),
        "total_withdrawals": 0.0,
        "units_purchased": round(total_units, 4),
        "units_redeemed": 0.0,
        "remaining_units": round(total_units, 4),
        "final_value": round(final_value, 2),
        "gain_loss": round(gain, 2),
        "total_return": tot_ret,
        "xirr": xirr_val,
        "final_date": final_date.isoformat(),
        "final_nav": round(final_nav, 4),
        "transactions": transactions,
    }


def lumpsum_historical(
    dates: Sequence[date],
    navs: Sequence[float],
    start_date: date,
    end_date: date,
    initial_amount: float,
) -> dict:
    """Historical NAV-based Lump Sum simulation."""
    if initial_amount <= 0 or not dates or start_date >= end_date:
        raise ValueError("Invalid Lump Sum simulation parameters.")

    obs = _find_next_valid_nav(dates, navs, start_date, end_date)
    if obs is None:
        raise ValueError("No valid NAV observations found in the selected date range.")

    buy_date, buy_nav = obs
    units = initial_amount / buy_nav
    final_date = dates[-1]
    final_nav = float(navs[-1])
    final_value = units * final_nav
    gain = final_value - initial_amount
    tot_ret = total_return(buy_nav, final_nav)
    xirr_val = calculate_xirr([(buy_date, -initial_amount), (final_date, final_value)])

    # Build growth curve
    growth_dates = [d.isoformat() for d in dates if d >= buy_date]
    growth_values = [round(units * float(v), 2) for d, v in zip(dates, navs) if d >= buy_date]

    return {
        "mode": "historical",
        "calculator": "Lump Sum",
        "total_invested": round(initial_amount, 2),
        "total_withdrawals": 0.0,
        "units_purchased": round(units, 4),
        "units_redeemed": 0.0,
        "remaining_units": round(units, 4),
        "final_value": round(final_value, 2),
        "gain_loss": round(gain, 2),
        "total_return": tot_ret,
        "xirr": xirr_val,
        "buy_date": buy_date.isoformat(),
        "buy_nav": round(buy_nav, 4),
        "final_date": final_date.isoformat(),
        "final_nav": round(final_nav, 4),
        "growth_dates": growth_dates,
        "growth_values": growth_values,
        "transactions": [
            {
                "scheduled_date": start_date.isoformat(),
                "transaction_date": buy_date.isoformat(),
                "type": "Lump Sum Purchase",
                "amount": round(initial_amount, 2),
                "nav": round(buy_nav, 4),
                "units": round(units, 4),
                "cumulative_units": round(units, 4),
                "market_value": round(initial_amount, 2),
            }
        ],
    }


def swp_historical(
    dates: Sequence[date],
    navs: Sequence[float],
    start_date: date,
    end_date: date,
    initial_amount: float,
    monthly_withdrawal: float,
) -> dict:
    """Historical NAV-based SWP simulation. Stops when units are depleted."""
    if initial_amount <= 0 or monthly_withdrawal <= 0 or not dates or start_date >= end_date:
        raise ValueError("Invalid SWP simulation parameters.")

    obs = _find_next_valid_nav(dates, navs, start_date, end_date)
    if obs is None:
        raise ValueError("No valid NAV observations found in the selected date range.")

    buy_date, buy_nav = obs
    remaining_units = initial_amount / buy_nav
    units_purchased = remaining_units
    units_redeemed = 0.0
    total_withdrawals = 0.0
    depletion_date = None

    cash_flows: list[tuple[date, float]] = [(buy_date, -initial_amount)]
    transactions = [
        {
            "scheduled_date": start_date.isoformat(),
            "transaction_date": buy_date.isoformat(),
            "type": "Initial Purchase",
            "amount": round(initial_amount, 2),
            "nav": round(buy_nav, 4),
            "units": round(units_purchased, 4),
            "cumulative_units": round(remaining_units, 4),
            "market_value": round(initial_amount, 2),
        }
    ]

    step = 1
    while remaining_units > 1e-8:
        sched_date = _add_months(buy_date, step)
        if sched_date > end_date:
            break
        w_obs = _find_next_valid_nav(dates, navs, sched_date, end_date)
        if w_obs is None:
            break
        tx_date, tx_nav = w_obs
        current_val = remaining_units * tx_nav
        actual_withdrawal = min(monthly_withdrawal, current_val)
        redeemed = actual_withdrawal / tx_nav
        remaining_units = max(0.0, remaining_units - redeemed)
        units_redeemed += redeemed
        total_withdrawals += actual_withdrawal
        cash_flows.append((tx_date, actual_withdrawal))

        if remaining_units <= 1e-6:
            remaining_units = 0.0
            depletion_date = tx_date.isoformat()

        transactions.append(
            {
                "scheduled_date": sched_date.isoformat(),
                "transaction_date": tx_date.isoformat(),
                "type": "SWP Withdrawal",
                "amount": round(actual_withdrawal, 2),
                "nav": round(tx_nav, 4),
                "units": round(-redeemed, 4),
                "cumulative_units": round(remaining_units, 4),
                "market_value": round(remaining_units * tx_nav, 2),
            }
        )
        step += 1

    final_date = dates[-1]
    final_nav = float(navs[-1])
    final_value = remaining_units * final_nav
    if final_value > 0:
        cash_flows.append((final_date, final_value))
    xirr_val = calculate_xirr(cash_flows)
    gain_loss = (total_withdrawals + final_value) - initial_amount

    return {
        "mode": "historical",
        "calculator": "SWP",
        "total_invested": round(initial_amount, 2),
        "total_withdrawals": round(total_withdrawals, 2),
        "units_purchased": round(units_purchased, 4),
        "units_redeemed": round(units_redeemed, 4),
        "remaining_units": round(remaining_units, 4),
        "final_value": round(final_value, 2),
        "gain_loss": round(gain_loss, 2),
        "total_return": (gain_loss / initial_amount) if initial_amount > 0 else None,
        "xirr": xirr_val,
        "depletion_date": depletion_date,
        "final_date": final_date.isoformat(),
        "final_nav": round(final_nav, 4),
        "transactions": transactions,
    }

