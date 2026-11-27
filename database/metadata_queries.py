"""Query helpers for enriched scheme metadata, validated Indian indices, category returns, and benchmark mapping."""

from __future__ import annotations

import json
from datetime import date
from typing import Any, Optional

from config import (
    BENCHMARK_MAPPING_PARQUET_PATH,
    CATEGORY_RETURNS_PARQUET_PATH,
    INDEX_MASTER_PARQUET_PATH,
    SCHEME_METADATA_PARQUET_PATH,
    VALIDATION_DIR,
)
from database.connection import get_connection


def get_enriched_scheme_metadata(scheme_code: int) -> Optional[dict[str, Any]]:
    """Fetch full enriched metadata (AUM, TER, Riskometer, Manager, Objective, Mandate, Benchmark) for a scheme."""
    if not SCHEME_METADATA_PARQUET_PATH.exists():
        return None
    pq = str(SCHEME_METADATA_PARQUET_PATH).replace("\\", "/")
    with get_connection(read_only=True) as conn:
        row = conn.execute(
            f"""
            SELECT scheme_code, scheme_name, fund_name_latest, isin, isin2, amc,
                   category_group, category_sub, scheme_type, plan_type, investment_option,
                   is_active, is_stale, first_nav_date, latest_nav_date, latest_nav,
                   total_observations, history_years, amfi_ssd_fund_id,
                   aum_cr, aum_date, ter_direct, ter_regular, ter_date,
                   riskometer, potential_risk_class, declared_benchmark, benchmark_tier1_filed, benchmark_tier2,
                   fund_managers, objective, asset_allocation_mandate, exit_load,
                   min_application_amount, min_additional_amount, terms_sip, terms_redemption,
                   allotment_date, ssd_status, sebi_category, ssd_fund_type, is_sif
            FROM read_parquet('{pq}')
            WHERE scheme_code = ?
            LIMIT 1
            """,
            [int(scheme_code)],
        ).fetchone()
    if not row:
        return None
    cols = [
        "scheme_code", "scheme_name", "fund_name_latest", "isin", "isin2", "amc",
        "category_group", "category_sub", "scheme_type", "plan_type", "investment_option",
        "is_active", "is_stale", "first_nav_date", "latest_nav_date", "latest_nav",
        "total_observations", "history_years", "amfi_ssd_fund_id",
        "aum_cr", "aum_date", "ter_direct", "ter_regular", "ter_date",
        "riskometer", "potential_risk_class", "declared_benchmark", "benchmark_tier1_filed", "benchmark_tier2",
        "fund_managers", "objective", "asset_allocation_mandate", "exit_load",
        "min_application_amount", "min_additional_amount", "terms_sip", "terms_redemption",
        "allotment_date", "ssd_status", "sebi_category", "ssd_fund_type", "is_sif",
    ]
    out = dict(zip(cols, row))
    for dk in ("first_nav_date", "latest_nav_date"):
        if out.get(dk) is not None and hasattr(out[dk], "isoformat"):
            out[dk] = out[dk].isoformat()
    if out.get("declared_benchmark"):
        out["benchmark_availability_note"] = "Declared benchmark historical data is currently unavailable."
    else:
        out["benchmark_availability_note"] = "Declared benchmark not specified; historical data is currently unavailable."
    if BENCHMARK_MAPPING_PARQUET_PATH.exists():
        bm_pq = str(BENCHMARK_MAPPING_PARQUET_PATH).replace("\\", "/")
        with get_connection(read_only=True) as conn:
            bm = conn.execute(
                f"SELECT matched_pri_index_id, benchmark_match_status FROM read_parquet('{bm_pq}') WHERE scheme_code = ? LIMIT 1",
                [int(scheme_code)],
            ).fetchone()
        if bm and bm[0]:
            out["matched_pri_index_id"] = bm[0]
            out["benchmark_match_status"] = bm[1]
            out["benchmark_availability_note"] = (
                f"Matched PRI proxy available ({bm[0]}). Note: PRI excludes reinvested dividends and is not an exact TRI benchmark."
            )
    return out


def list_validated_indices() -> list[dict[str, Any]]:
    """Return metadata for all validated Indian PRI indices."""
    if not INDEX_MASTER_PARQUET_PATH.exists():
        return []
    pq = str(INDEX_MASTER_PARQUET_PATH).replace("\\", "/")
    with get_connection(read_only=True) as conn:
        rows = conn.execute(
            f"""
            SELECT index_id, ANY_VALUE(index_name) AS index_name,
                   ANY_VALUE(index_group) AS index_group,
                   ANY_VALUE(index_type) AS index_type,
                   ANY_VALUE(source) AS source,
                   COUNT(*) AS observations,
                   MIN(date) AS min_date,
                   MAX(date) AS max_date,
                   LAST(index_value ORDER BY date) AS latest_value
            FROM read_parquet('{pq}')
            GROUP BY index_id
            ORDER BY index_group, index_name
            """
        ).fetchall()
    return [
        {
            "index_id": r[0],
            "index_name": r[1],
            "index_group": r[2],
            "index_type": r[3],
            "source": r[4],
            "observations": int(r[5]),
            "min_date": r[6].isoformat() if r[6] else None,
            "max_date": r[7].isoformat() if r[7] else None,
            "latest_value": float(r[8]) if r[8] is not None else None,
        }
        for r in rows
    ]


def get_index_series(
    index_id: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> tuple[list[date], list[float], Optional[dict[str, Any]]]:
    """Fetch validated PRI index date & value series."""
    if not INDEX_MASTER_PARQUET_PATH.exists():
        return [], [], None
    pq = str(INDEX_MASTER_PARQUET_PATH).replace("\\", "/")
    clauses = ["index_id = ?"]
    params: list[Any] = [index_id]
    if start_date:
        clauses.append("date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("date <= ?")
        params.append(end_date)
    where = " AND ".join(clauses)
    with get_connection(read_only=True) as conn:
        rows = conn.execute(
            f"SELECT date, index_value, index_name, index_group, index_type FROM read_parquet('{pq}') WHERE {where} ORDER BY date ASC",
            params,
        ).fetchall()
    if not rows:
        return [], [], None
    meta = {
        "index_id": index_id,
        "index_name": rows[0][2],
        "index_group": rows[0][3],
        "index_type": rows[0][4],
    }
    return [r[0] for r in rows], [float(r[1]) for r in rows], meta


def list_actual_categories(plan_mode: str = "Direct") -> list[dict[str, Any]]:
    """List categories available in category_returns.parquet for Direct or Regular Growth."""
    if not CATEGORY_RETURNS_PARQUET_PATH.exists():
        return []
    pq = str(CATEGORY_RETURNS_PARQUET_PATH).replace("\\", "/")
    with get_connection(read_only=True) as conn:
        rows = conn.execute(
            f"""
            SELECT category_group, category_sub, COUNT(*) AS months,
                   MIN(period_date) AS min_date, MAX(period_date) AS max_date,
                   MAX(fund_count) AS max_funds
            FROM read_parquet('{pq}')
            WHERE plan_mode = ?
            GROUP BY 1, 2
            ORDER BY 1, 2
            """,
            [plan_mode],
        ).fetchall()
    return [
        {
            "category_group": r[0],
            "category_sub": r[1],
            "months": int(r[2]),
            "min_date": r[3].isoformat() if r[3] else None,
            "max_date": r[4].isoformat() if r[4] else None,
            "max_funds": int(r[5]),
        }
        for r in rows
    ]


def get_actual_category_series(
    category_sub: str,
    plan_mode: str = "Direct",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> tuple[list[date], list[float], list[dict[str, Any]]]:
    """Fetch normalized chained index & monthly return records for an actual category."""
    if not CATEGORY_RETURNS_PARQUET_PATH.exists():
        return [], [], []
    pq = str(CATEGORY_RETURNS_PARQUET_PATH).replace("\\", "/")
    clauses = ["plan_mode = ?", "category_sub = ?"]
    params: list[Any] = [plan_mode, category_sub]
    if start_date:
        clauses.append("last_obs_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("last_obs_date <= ?")
        params.append(end_date)
    where = " AND ".join(clauses)
    with get_connection(read_only=True) as conn:
        rows = conn.execute(
            f"""
            SELECT last_obs_date, normalized_index, eq_weighted_return, median_return, fund_count, positive_fund_pct, yr, mo
            FROM read_parquet('{pq}')
            WHERE {where}
            ORDER BY yr ASC, mo ASC
            """,
            params,
        ).fetchall()
    dates = [r[0] for r in rows]
    vals = [float(r[1]) for r in rows]
    records = [
        {
            "date": r[0].isoformat(),
            "normalized_index": float(r[1]),
            "eq_weighted_return": float(r[2]),
            "median_return": float(r[3]),
            "fund_count": int(r[4]),
            "positive_fund_pct": float(r[5]),
            "year": int(r[6]),
            "month": int(r[7]),
        }
        for r in rows
    ]
    return dates, vals, records


def get_validation_reports_summary() -> dict[str, Any]:
    """Load index and metadata validation summaries for transparency & About page."""
    out: dict[str, Any] = {}
    for key, fname in (
        ("indices", "index_validation_report.json"),
        ("metadata", "metadata_validation_report.json"),
        ("categories", "category_build_report.json"),
    ):
        fp = VALIDATION_DIR / fname
        if fp.exists():
            with open(fp, "r", encoding="utf-8") as fh:
                out[key] = json.load(fh)
    return out

