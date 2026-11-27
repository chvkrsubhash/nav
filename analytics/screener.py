"""Screener helpers and formula-injection-safe CSV export."""

from __future__ import annotations

import csv
import io
from typing import Any


def sanitize_csv_cell(val: Any) -> str:
    """Prevent spreadsheet formula injection by prefixing risky leading characters."""
    if val is None:
        return ""
    s = str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def export_screener_csv(rows: list[dict[str, Any]]) -> str:
    """Serialize screener rows to a formula-safe CSV string."""
    output = io.StringIO()
    headers = [
        "Scheme Code",
        "Scheme Name",
        "Fund House",
        "Reference Category",
        "Plan Type",
        "Investment Option",
        "Latest NAV",
        "Latest NAV Date",
        "1M Return (%)",
        "3M Return (%)",
        "6M Return (%)",
        "1Y Return (%)",
        "3Y CAGR (%)",
        "5Y CAGR (%)",
        "10Y CAGR (%)",
        "Annualized Volatility (%)",
        "Max Drawdown (%)",
        "Available History (Years)",
        "Stale (>90d)",
    ]
    writer = csv.writer(output)
    writer.writerow(headers)

    def fmt_pct(v: Any) -> str:
        return f"{v * 100.0:.2f}" if v is not None else "N/A"

    for r in rows:
        writer.writerow(
            [
                r["scheme_code"],
                sanitize_csv_cell(r["scheme_name"]),
                sanitize_csv_cell(r["fund_house"]),
                sanitize_csv_cell(r["fund_category"]),
                sanitize_csv_cell(r["plan_type"]),
                sanitize_csv_cell(r["investment_option"]),
                f"{r['latest_nav']:.4f}" if r["latest_nav"] is not None else "N/A",
                r["latest_nav_date"] or "N/A",
                fmt_pct(r["ret_1m"]),
                fmt_pct(r["ret_3m"]),
                fmt_pct(r["ret_6m"]),
                fmt_pct(r["ret_1y"]),
                fmt_pct(r["cagr_3y"]),
                fmt_pct(r["cagr_5y"]),
                fmt_pct(r["cagr_10y"]),
                fmt_pct(r["ann_volatility"]),
                fmt_pct(r["max_drawdown"]),
                f"{r['history_years']:.2f}",
                "Yes" if r.get("is_stale") else "No",
            ]
        )
    return output.getvalue()

