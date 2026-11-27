"""Parameterized DuckDB queries for NAV history, scheme search, and screener."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional

from config import MAX_QUERY_LIMIT, NAV_PARQUET_PATH, SCHEME_SUMMARY_PARQUET_PATH
from database.connection import get_connection, is_database_ready
from database.schema import load_reference_funds


def search_schemes(query: str, limit: int = 30) -> list[dict[str, Any]]:
    """Search schemes by scheme_name or scheme_code using parameterized SQL."""
    if not is_database_ready():
        return []
    q = (query or "").strip()
    lim = max(1, min(int(limit), 100))
    summary_path = str(SCHEME_SUMMARY_PARQUET_PATH).replace("\\", "/")

    with get_connection(read_only=True) as conn:
        if q.isdigit():
            rows = conn.execute(
                f"""
                SELECT scheme_code, scheme_name, plan_type, investment_option,
                       first_nav_date, latest_nav_date, latest_nav, history_years
                FROM read_parquet('{summary_path}')
                WHERE CAST(scheme_code AS VARCHAR) LIKE ?
                   OR LOWER(scheme_name) LIKE ?
                ORDER BY
                    CASE WHEN scheme_code = ? THEN 0 ELSE 1 END,
                    total_observations DESC
                LIMIT ?
                """,
                [f"{q}%", f"%{q.lower()}%", int(q), lim],
            ).fetchall()
        elif q:
            tokens = [t for t in q.lower().split() if t]
            where_clauses = " AND ".join(["LOWER(scheme_name) LIKE ?" for _ in tokens])
            params: list[Any] = [f"%{t}%" for t in tokens]
            params.append(lim)
            rows = conn.execute(
                f"""
                SELECT scheme_code, scheme_name, plan_type, investment_option,
                       first_nav_date, latest_nav_date, latest_nav, history_years
                FROM read_parquet('{summary_path}')
                WHERE {where_clauses}
                ORDER BY total_observations DESC, scheme_name ASC
                LIMIT ?
                """,
                params,
            ).fetchall()
        else:
            rows = conn.execute(
                f"""
                SELECT scheme_code, scheme_name, plan_type, investment_option,
                       first_nav_date, latest_nav_date, latest_nav, history_years
                FROM read_parquet('{summary_path}')
                ORDER BY total_observations DESC, scheme_name ASC
                LIMIT ?
                """,
                [lim],
            ).fetchall()

    return [
        {
            "scheme_code": r[0],
            "scheme_name": r[1],
            "plan_type": r[2],
            "investment_option": r[3],
            "first_nav_date": r[4].isoformat() if r[4] else None,
            "latest_nav_date": r[5].isoformat() if r[5] else None,
            "latest_nav": float(r[6]) if r[6] is not None else None,
            "history_years": float(r[7]) if r[7] is not None else 0.0,
        }
        for r in rows
    ]


def get_scheme_info(scheme_code: int) -> Optional[dict[str, Any]]:
    """Fetch metadata and precomputed summary for a single scheme_code."""
    if not is_database_ready():
        return None
    summary_path = str(SCHEME_SUMMARY_PARQUET_PATH).replace("\\", "/")
    with get_connection(read_only=True) as conn:
        row = conn.execute(
            f"""
            SELECT scheme_code, scheme_name, isin, fund_house, plan_type, investment_option,
                   first_nav_date, latest_nav_date, latest_nav, total_observations, history_years,
                   is_stale, ret_1m, ret_3m, ret_6m, ret_1y, cagr_3y, cagr_5y, cagr_10y,
                   ann_volatility, max_drawdown
            FROM read_parquet('{summary_path}')
            WHERE scheme_code = ?
            LIMIT 1
            """,
            [int(scheme_code)],
        ).fetchone()

    if not row:
        return None
    return {
        "scheme_code": row[0],
        "scheme_name": row[1],
        "isin": row[2],
        "fund_house": row[3],
        "plan_type": row[4],
        "investment_option": row[5],
        "first_nav_date": row[6].isoformat() if row[6] else None,
        "latest_nav_date": row[7].isoformat() if row[7] else None,
        "latest_nav": float(row[8]) if row[8] is not None else None,
        "total_observations": int(row[9]),
        "history_years": float(row[10]) if row[10] is not None else 0.0,
        "is_stale": bool(row[11]),
        "ret_1m": row[12],
        "ret_3m": row[13],
        "ret_6m": row[14],
        "ret_1y": row[15],
        "cagr_3y": row[16],
        "cagr_5y": row[17],
        "cagr_10y": row[18],
        "ann_volatility": row[19],
        "max_drawdown": row[20],
    }


def get_nav_series(
    scheme_code: int,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> tuple[list[date], list[float], list[float]]:
    """Fetch (dates, adjusted_navs, raw_navs) for one scheme ordered chronologically."""
    if not is_database_ready():
        return [], [], []
    nav_path = str(NAV_PARQUET_PATH).replace("\\", "/")
    clauses = ["scheme_code = ?"]
    params: list[Any] = [int(scheme_code)]
    if start_date is not None:
        clauses.append("date >= ?")
        params.append(start_date)
    if end_date is not None:
        clauses.append("date <= ?")
        params.append(end_date)

    where_sql = " AND ".join(clauses)
    with get_connection(read_only=True) as conn:
        rows = conn.execute(
            f"""
            SELECT date, adjusted_nav, nav
            FROM read_parquet('{nav_path}')
            WHERE {where_sql}
            ORDER BY date ASC
            """,
            params,
        ).fetchall()

    dates = [r[0] for r in rows]
    adj = [float(r[1]) for r in rows]
    raw = [float(r[2]) for r in rows]
    return dates, adj, raw


def get_multi_nav_series(
    scheme_codes: list[int],
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[int, tuple[list[date], list[float]]]:
    """Fetch (dates, adjusted_navs) for multiple schemes in a single Parquet scan."""
    if not is_database_ready() or not scheme_codes:
        return {}
    clean_codes = [int(c) for c in scheme_codes]
    nav_path = str(NAV_PARQUET_PATH).replace("\\", "/")
    placeholders = ",".join(["?"] * len(clean_codes))
    clauses = [f"scheme_code IN ({placeholders})"]
    params: list[Any] = list(clean_codes)
    if start_date is not None:
        clauses.append("date >= ?")
        params.append(start_date)
    if end_date is not None:
        clauses.append("date <= ?")
        params.append(end_date)

    where_sql = " AND ".join(clauses)
    with get_connection(read_only=True) as conn:
        rows = conn.execute(
            f"""
            SELECT scheme_code, date, adjusted_nav
            FROM read_parquet('{nav_path}')
            WHERE {where_sql}
            ORDER BY scheme_code ASC, date ASC
            """,
            params,
        ).fetchall()

    result: dict[int, tuple[list[date], list[float]]] = {c: ([], []) for c in clean_codes}
    for code, d, val in rows:
        result[int(code)][0].append(d)
        result[int(code)][1].append(float(val))
    return result


def get_validated_reference_funds() -> dict[str, list[dict[str, Any]]]:
    """Return reference funds enriched with actual scheme names and availability."""
    ref_map = load_reference_funds()
    if not ref_map:
        return {}
    all_codes = [code for cats in ref_map.values() for code in cats.values()]
    found_info: dict[int, dict[str, Any]] = {}
    if is_database_ready() and all_codes:
        summary_path = str(SCHEME_SUMMARY_PARQUET_PATH).replace("\\", "/")
        placeholders = ",".join(["?"] * len(all_codes))
        with get_connection(read_only=True) as conn:
            rows = conn.execute(
                f"""
                SELECT scheme_code, scheme_name, first_nav_date, latest_nav_date, history_years
                FROM read_parquet('{summary_path}')
                WHERE scheme_code IN ({placeholders})
                """,
                all_codes,
            ).fetchall()
        for r in rows:
            found_info[int(r[0])] = {
                "scheme_name": r[1],
                "first_nav_date": r[2].isoformat() if r[2] else None,
                "latest_nav_date": r[3].isoformat() if r[3] else None,
                "history_years": float(r[4]) if r[4] is not None else 0.0,
            }

    enriched: dict[str, list[dict[str, Any]]] = {}
    for ftype, cats in ref_map.items():
        items = []
        for cat_name, code in cats.items():
            info = found_info.get(int(code))
            items.append(
                {
                    "category": cat_name,
                    "scheme_code": int(code),
                    "scheme_name": info["scheme_name"] if info else f"Scheme {code} (Not in Dataset)",
                    "available": info is not None,
                    "first_nav_date": info["first_nav_date"] if info else None,
                    "latest_nav_date": info["latest_nav_date"] if info else None,
                    "history_years": info["history_years"] if info else 0.0,
                }
            )
        enriched[ftype] = items
    return enriched


def resolve_duration_dates(
    duration: str,
    max_date: Optional[date],
    custom_start: Optional[str] = None,
    custom_end: Optional[str] = None,
) -> tuple[Optional[date], Optional[date]]:
    """Convert a duration code ('1M', '3M', ..., 'ALL', 'CUSTOM') to (start_date, end_date)."""
    if max_date is None:
        return None, None
    dur = (duration or "1Y").upper()
    if dur == "CUSTOM":
        s = date.fromisoformat(custom_start) if custom_start else None
        e = date.fromisoformat(custom_end) if custom_end else max_date
        return s, e
    if dur == "ALL":
        return None, max_date

    days_map = {
        "1M": 30,
        "3M": 91,
        "6M": 182,
        "1Y": 365,
        "2Y": 730,
        "3Y": 1096,
        "5Y": 1826,
        "10Y": 3652,
    }
    delta = days_map.get(dur, 365)
    return max_date - timedelta(days=delta), max_date


def get_screener_schemes(
    filters: dict[str, Any],
    sort_by: str = "ret_1y",
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    """Query precomputed scheme_summary with filters, sorting, and server-side pagination."""
    if not is_database_ready():
        return {"rows": [], "total_matched": 0, "total_schemes": 0, "avg_cagr_3y": None, "positive_rate": None}

    summary_path = str(SCHEME_SUMMARY_PARQUET_PATH).replace("\\", "/")
    allowed_sort = {
        "scheme_name", "scheme_code", "fund_house", "plan_type", "investment_option",
        "latest_nav", "latest_nav_date", "ret_1m", "ret_3m", "ret_6m", "ret_1y",
        "cagr_3y", "cagr_5y", "cagr_10y", "ann_volatility", "max_drawdown", "history_years",
    }
    sort_col = sort_by if sort_by in allowed_sort else "ret_1y"
    direction = "ASC" if str(sort_dir).lower() == "asc" else "DESC"

    clauses = ["1=1"]
    params: list[Any] = []

    if filters.get("q"):
        q = str(filters["q"]).strip().lower()
        if q.isdigit():
            clauses.append("(CAST(scheme_code AS VARCHAR) LIKE ? OR LOWER(scheme_name) LIKE ?)")
            params.extend([f"{q}%", f"%{q}%"])
        else:
            clauses.append("LOWER(scheme_name) LIKE ?")
            params.append(f"%{q}%")

    if filters.get("fund_house"):
        clauses.append("fund_house = ?")
        params.append(filters["fund_house"])

    if filters.get("plan_type"):
        clauses.append("plan_type = ?")
        params.append(filters["plan_type"])

    if filters.get("investment_option"):
        clauses.append("investment_option = ?")
        params.append(filters["investment_option"])

    if filters.get("ref_category"):
        clauses.append("reference_category = ?")
        params.append(filters["ref_category"])

    if filters.get("min_history") is not None:
        clauses.append("history_years >= ?")
        params.append(float(filters["min_history"]))

    numeric_ranges = [
        ("min_nav", "latest_nav >= ?"),
        ("max_nav", "latest_nav <= ?"),
        ("min_ret_1y", "ret_1y >= ?"),
        ("max_ret_1y", "ret_1y <= ?"),
        ("min_cagr_3y", "cagr_3y >= ?"),
        ("max_cagr_3y", "cagr_3y <= ?"),
        ("min_vol", "ann_volatility >= ?"),
        ("max_vol", "ann_volatility <= ?"),
        ("min_mdd", "max_drawdown >= ?"),
        ("max_mdd", "max_drawdown <= ?"),
    ]
    for key, sql_cond in numeric_ranges:
        if filters.get(key) is not None:
            clauses.append(sql_cond)
            params.append(float(filters[key]))

    if filters.get("exclude_stale"):
        clauses.append("is_stale = FALSE")

    where_sql = " AND ".join(clauses)
    offset = max(0, (int(page) - 1) * int(page_size))
    lim = max(1, min(int(page_size), MAX_QUERY_LIMIT))

    with get_connection(read_only=True) as conn:
        total_all = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{summary_path}')").fetchone()[0]
        agg = conn.execute(
            f"""
            SELECT COUNT(*),
                   AVG(cagr_3y),
                   AVG(CASE WHEN ret_1y > 0 THEN 1.0 WHEN ret_1y IS NOT NULL THEN 0.0 END) * 100.0
            FROM read_parquet('{summary_path}')
            WHERE {where_sql}
            """,
            params,
        ).fetchone()

        rows = conn.execute(
            f"""
            SELECT scheme_code, scheme_name, fund_house, reference_category, plan_type,
                   investment_option, latest_nav, latest_nav_date, ret_1m, ret_3m, ret_6m,
                   ret_1y, cagr_3y, cagr_5y, cagr_10y, ann_volatility, max_drawdown,
                   history_years, is_stale
            FROM read_parquet('{summary_path}')
            WHERE {where_sql}
            ORDER BY {sort_col} {direction} NULLS LAST
            LIMIT ? OFFSET ?
            """,
            params + [lim, offset],
        ).fetchall()

    formatted_rows = [
        {
            "scheme_code": r[0],
            "scheme_name": r[1],
            "fund_house": r[2],
            "fund_category": r[3] or "Unclassified",
            "plan_type": r[4],
            "investment_option": r[5],
            "latest_nav": float(r[6]) if r[6] is not None else None,
            "latest_nav_date": r[7].isoformat() if r[7] else None,
            "ret_1m": r[8],
            "ret_3m": r[9],
            "ret_6m": r[10],
            "ret_1y": r[11],
            "cagr_3y": r[12],
            "cagr_5y": r[13],
            "cagr_10y": r[14],
            "ann_volatility": r[15],
            "max_drawdown": r[16],
            "history_years": float(r[17]) if r[17] is not None else 0.0,
            "is_stale": bool(r[18]),
        }
        for r in rows
    ]

    return {
        "rows": formatted_rows,
        "total_matched": int(agg[0]),
        "total_schemes": int(total_all),
        "avg_cagr_3y": float(agg[1]) if agg[1] is not None else None,
        "positive_rate": float(agg[2]) if agg[2] is not None else None,
    }

