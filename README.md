---
title: NAV Research
emoji: 📊
colorFrom: blue
colorTo: green
sdk: gradio
app_file: hf_app.py
pinned: false
---

# Mutual Fund Analytics & Research Platform

A personal portfolio and financial data analytics web application for exploring, comparing, and analyzing historical Indian mutual fund NAV data. Built with Flask, DuckDB, Polars, Apache Parquet, NumPy, SciPy, ReportLab, Bootstrap 5, and Plotly.js.

## Features (9 Analytical Modules)

1. **Compare Mutual Funds** — Compare up to 7 schemes (+1 optional reference fund) on normalized ₹10,000 growth and historical NAV.
2. **Peer Fund Analysis** — Aligned comparison of 2 schemes against a Reference Fund across 13 performance and risk metrics.
3. **Category Performance Heatmap** — Calendar-year return matrix across 69 configured reference fund categories.
4. **Individual Fund Analysis** — 14 performance, drawdown recovery, and monthly consistency cards for a single scheme.
5. **Fund Explorer & Screener** — Server-side paginated, sortable, and filterable screener with CSV export.
6. **Market & Category Overview** — Broad scheme universe KPIs, return distribution, and reference category rankings.
7. **Market Cycle Analysis** — Bull, Bear, and Correction phase detection with underwater drawdown charts.
8. **Investment Calculators** — SIP, Lump Sum, and SWP in both Hypothetical Expected-Return and Historical NAV Simulation modes (with XIRR, CSV, and PDF export).
9. **About, Methodology & Disclaimer** — Full documentation of formulas, data policies, and risk disclaimers.

## Local Installation

```bash
cd mutual-fund-analytics
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Importing the Historical CSV Dataset

Place `amfi_nav_master.csv` in `data/raw/` (or in the parent directory `../amfi_nav_master.csv`, or set `MF_RAW_CSV_PATH`). Then run:

```bash
python scripts/import_data.py
```

This script:
1. Streams and validates the CSV using DuckDB (`memory_limit=2GB`).
2. Identifies conflicting NAV observations and abnormal NAV jumps / potential unit splits.
3. Applies verified adjustments from `configuration/nav_adjustments.json` to `adjusted_nav` while preserving original `nav`.
4. Writes ZSTD-compressed `data/processed/nav_history.parquet`.
5. Precomputes `data/processed/scheme_summary.parquet` and refreshes `data/analytics.duckdb`.

To validate the imported dataset or refresh metrics independently:

```bash
python scripts/validate_data.py
python scripts/refresh_metrics.py
```

## Running the Application

```bash
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Running Automated Tests

```bash
pytest -v
```



## Advanced Financial Analytics Expansion (14-Page Platform)

### New Modules Added
8. **SIP Performance & Monthly Investment Analysis (`/sip-analysis`)**: Historical monthly SIP simulation using actual adjusted NAVs, configurable contribution day (1–31), stop-contribution date with later valuation date, annual step-up %, rolling SIP consistency XIRR distribution, and CSV/PDF export.
9. **Fund Correlation Matrix (`/correlation`)**: Pearson & Spearman rank correlation on aligned daily/weekly/monthly returns (no forward-filling), 7-tier diverging matrix, rolling correlation, pairwise scatter, and normalized growth comparison.
10. **Monthly Seasonality Analysis (`/monthly-seasonality`)**: Year-by-month return heatmap, 15 summary metrics (best/worst month, most/least consistent month with ≥ 3 obs, positive/negative streaks), Jan–Dec statistics table, and optional reference fund comparison.
11. **Monte Carlo Investment Simulation (`/monte-carlo`)**: Vectorized NumPy engine supporting Geometric Brownian Motion and Historical Bootstrap (1,000 / 5,000 / 10,000 paths), optional monthly contributions, reproducible random seeds, percentile fan charts, and target/loss frequencies.
12. **Financial Formula Library (`/formula-library`)**: Searchable KaTeX reference backed by `configuration/formula_registry.json` documenting all 9 categories (A–I) with exact Python function references.

### Global Moving Disclaimer Banner
- Persistent CSS-animated ticker below the top header on all 14 pages with Pause/Resume control, hover/focus pause, `prefers-reduced-motion` static fallback, and theme-aware Milky Light / Neon Dark styling.

### Running Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
