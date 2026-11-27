# Financial Calculation Methodology

- **Total Return:** `(Ending Adjusted NAV / Starting Adjusted NAV) - 1`
- **CAGR:** `(Ending / Starting)^(365.25 / Actual Days) - 1` (computed only for periods >= 365 days)
- **Simple Annualized Return:** `Total Return / (Actual Days / 365.25)`
- **Annualized Volatility:** Sample standard deviation of periodic returns * `sqrt(Annualization Factor)` (252 for trading-day observations; adjusted for weekly/monthly schedules)
- **Maximum Drawdown:** Minimum of `(NAV / Running Peak) - 1` using an O(n) running maximum
- **Recovery Period:** Calendar days from maximum drawdown trough to the first subsequent date where `NAV >= Preceding Peak`
- **Sharpe Ratio:** `Annualized Mean Excess Return / Annualized Volatility` (using an illustrative 6.00% p.a. risk-free rate)
- **Sortino Ratio:** `Annualized Mean Excess Return / Annualized Downside Deviation`
- **Alpha & Beta:** Ordinary least-squares regression of aligned fund excess returns against reference excess returns
- **Tracking Error:** Annualized standard deviation of `(Fund Return - Reference Return)`
- **Calendar-Year Return:** Uses last valid NAV within 7 calendar days of Dec 31; incomplete current year is labeled `YTD`
- **XIRR:** Numerical root-finding (Brent's method) on actual calendar-day cash flows



## Advanced Analytics Methodologies

### Historical SIP & Rolling Consistency (`analytics/sip_analysis.py`)
- Scheduled monthly dates clamp to the month's final calendar day when the chosen day (e.g., 31) does not exist.
- Contributions execute on the next valid NAV observation on or after the scheduled date within `[start_date, end_date]` without inventing missing NAVs.
- XIRR is solved numerically over actual dated cash flows (`scipy.optimize.brentq`).

### Fund Correlation Matrix (`analytics/correlation.py`)
- Computed strictly on aligned periodic simple returns (Daily, Weekly, Monthly) without forward-filling missing NAVs.
- Spearman correlation applies average-tied ranking before computing Pearson correlation.
- Minimum paired observation thresholds: 10 (daily), 6 (weekly), 4 (monthly).

### Monthly Seasonality (`analytics/monthly_seasonality.py`)
- Month-end returns use the last valid NAV within 7 calendar days of month-end; incomplete trailing months are excluded and missing months interrupt consecutive streaks.

### Monte Carlo Simulation (`analytics/monte_carlo.py`)
- Geometric Brownian Motion: $S(t + \Delta t) = S(t) \exp[(\mu - \sigma^2/2)\Delta t + \sigma\sqrt{\Delta t}\,Z]$, where $\mu$ is calibrated from annualized mean log return $+ \frac{1}{2}\sigma^2$ so variance adjustment is never subtracted twice.
- Results are model-dependent hypothetical frequencies, not predictions or guarantees.
