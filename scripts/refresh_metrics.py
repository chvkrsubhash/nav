"""Precompute scheme summary statistics and refresh DuckDB tables & metadata."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import duckdb
from config import (
    ANOMALIES_PARQUET_PATH,
    CONFLICTS_PARQUET_PATH,
    DUCKDB_MEMORY_LIMIT,
    DUCKDB_PATH,
    DUCKDB_THREADS,
    METADATA_JSON_PATH,
    NAV_PARQUET_PATH,
    PROCESSED_DIR,
    SCHEME_SUMMARY_PARQUET_PATH,
)
from database.schema import load_reference_funds


def refresh_all_metrics() -> None:
    """Compute scheme_summary.parquet, refresh analytics.duckdb, and save metadata JSON."""
    if not NAV_PARQUET_PATH.exists():
        raise FileNotFoundError(f"Processed NAV Parquet not found: {NAV_PARQUET_PATH}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    nav_pq = str(NAV_PARQUET_PATH).replace("\\", "/")
    sum_pq = str(SCHEME_SUMMARY_PARQUET_PATH).replace("\\", "/")

    # Build reference fund mapping table
    ref_map = load_reference_funds()
    ref_rows = [
        (int(code), ftype, cat)
        for ftype, cats in ref_map.items()
        for cat, code in cats.items()
    ]

    if DUCKDB_PATH.exists():
        DUCKDB_PATH.unlink()

    conn = duckdb.connect(str(DUCKDB_PATH))
    conn.execute(f"SET memory_limit='{DUCKDB_MEMORY_LIMIT}'")
    conn.execute(f"SET threads={DUCKDB_THREADS}")

    conn.execute(
        "CREATE OR REPLACE TEMP TABLE ref_lookup (scheme_code BIGINT, ref_type VARCHAR, ref_category VARCHAR)"
    )
    if ref_rows:
        vals = ", ".join(
            f"({c}, '{ft.replace(chr(39), chr(39)*2)}', '{cat.replace(chr(39), chr(39)*2)}')"
            for c, ft, cat in ref_rows
        )
        conn.execute(f"INSERT INTO ref_lookup VALUES {vals}")

    # Compute scheme summary in vectorized DuckDB SQL
    conn.execute(
        f"""
        COPY (
            WITH base_bounds AS (
                SELECT MAX(date) AS dataset_max_date FROM read_parquet('{nav_pq}')
            ),
            scheme_core AS (
                SELECT
                    scheme_code,
                    ARG_MAX(scheme_name, date) AS scheme_name,
                    ARG_MAX(isin, date) AS isin,
                    MIN(date) AS first_nav_date,
                    MAX(date) AS latest_nav_date,
                    ARG_MAX(adjusted_nav, date) AS latest_nav,
                    COUNT(*) AS total_observations,
                    DATEDIFF('day', MIN(date), MAX(date)) / 365.25 AS history_years
                FROM read_parquet('{nav_pq}')
                GROUP BY scheme_code
            ),
            horizon_navs AS (
                SELECT
                    n.scheme_code,
                    ARG_MAX(CASE WHEN n.date <= sc.latest_nav_date - 30  AND n.date >= sc.latest_nav_date - 45  THEN n.adjusted_nav END, n.date) AS nav_1m,
                    ARG_MAX(CASE WHEN n.date <= sc.latest_nav_date - 91  AND n.date >= sc.latest_nav_date - 106 THEN n.adjusted_nav END, n.date) AS nav_3m,
                    ARG_MAX(CASE WHEN n.date <= sc.latest_nav_date - 182 AND n.date >= sc.latest_nav_date - 197 THEN n.adjusted_nav END, n.date) AS nav_6m,
                    ARG_MAX(CASE WHEN n.date <= sc.latest_nav_date - 365 AND n.date >= sc.latest_nav_date - 380 THEN n.adjusted_nav END, n.date) AS nav_1y,
                    ARG_MAX(CASE WHEN n.date <= sc.latest_nav_date - 1096 AND n.date >= sc.latest_nav_date - 1111 THEN n.adjusted_nav END, n.date) AS nav_3y,
                    ARG_MAX(CASE WHEN n.date <= sc.latest_nav_date - 1096 AND n.date >= sc.latest_nav_date - 1111 THEN n.date END, n.date) AS date_3y,
                    ARG_MAX(CASE WHEN n.date <= sc.latest_nav_date - 1826 AND n.date >= sc.latest_nav_date - 1841 THEN n.adjusted_nav END, n.date) AS nav_5y,
                    ARG_MAX(CASE WHEN n.date <= sc.latest_nav_date - 1826 AND n.date >= sc.latest_nav_date - 1841 THEN n.date END, n.date) AS date_5y,
                    ARG_MAX(CASE WHEN n.date <= sc.latest_nav_date - 3652 AND n.date >= sc.latest_nav_date - 3667 THEN n.adjusted_nav END, n.date) AS nav_10y,
                    ARG_MAX(CASE WHEN n.date <= sc.latest_nav_date - 3652 AND n.date >= sc.latest_nav_date - 3667 THEN n.date END, n.date) AS date_10y
                FROM read_parquet('{nav_pq}') n
                JOIN scheme_core sc ON n.scheme_code = sc.scheme_code
                GROUP BY n.scheme_code
            ),
            risk_stats AS (
                SELECT
                    scheme_code,
                    CASE
                        WHEN COUNT(daily_ret) >= 20 THEN STDDEV_SAMP(daily_ret) * SQRT(252.0)
                        ELSE NULL
                    END AS ann_volatility,
                    CASE
                        WHEN COUNT(*) >= 2 THEN MIN((adjusted_nav / running_peak) - 1.0)
                        ELSE NULL
                    END AS max_drawdown
                FROM (
                    SELECT
                        scheme_code,
                        adjusted_nav,
                        CASE
                            WHEN LAG(adjusted_nav) OVER (PARTITION BY scheme_code ORDER BY date) > 0
                            THEN (adjusted_nav / LAG(adjusted_nav) OVER (PARTITION BY scheme_code ORDER BY date)) - 1.0
                            ELSE NULL
                        END AS daily_ret,
                        MAX(adjusted_nav) OVER (
                            PARTITION BY scheme_code ORDER BY date
                            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                        ) AS running_peak
                    FROM read_parquet('{nav_pq}')
                ) t
                GROUP BY scheme_code
            )
            SELECT
                sc.scheme_code,
                sc.scheme_name,
                sc.isin,
                CASE
                    WHEN LOWER(sc.scheme_name) LIKE 'hdfc %' THEN 'HDFC Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'sbi %' THEN 'SBI Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'icici prudential %' THEN 'ICICI Prudential Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'nippon india %' THEN 'Nippon India Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'axis %' THEN 'Axis Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'kotak %' THEN 'Kotak Mahindra Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'aditya birla %' THEN 'Aditya Birla Sun Life Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'uti %' THEN 'UTI Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'dsp %' THEN 'DSP Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'tata %' THEN 'Tata Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'mirae asset %' THEN 'Mirae Asset Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'franklin %' THEN 'Franklin Templeton Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'sundaram %' THEN 'Sundaram Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'canara robeco %' THEN 'Canara Robeco Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'bandhan %' THEN 'Bandhan Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'motilal oswal %' THEN 'Motilal Oswal Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'quant %' THEN 'Quant Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'ppfas %' OR LOWER(sc.scheme_name) LIKE 'parag parikh %' THEN 'PPFAS Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'edelweiss %' THEN 'Edelweiss Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'hsbc %' THEN 'HSBC Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'invesco %' THEN 'Invesco Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'lic mf %' THEN 'LIC Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'baroda bnp %' THEN 'Baroda BNP Paribas Mutual Fund'
                    WHEN LOWER(sc.scheme_name) LIKE 'pgim india %' THEN 'PGIM India Mutual Fund'
                    ELSE 'Unknown'
                END AS fund_house,
                CASE
                    WHEN LOWER(sc.scheme_name) LIKE '%direct%' THEN 'Direct'
                    WHEN LOWER(sc.scheme_name) LIKE '%regular%' THEN 'Regular'
                    ELSE 'Unknown'
                END AS plan_type,
                CASE
                    WHEN LOWER(sc.scheme_name) LIKE '%growth%' THEN 'Growth'
                    WHEN LOWER(sc.scheme_name) LIKE '%idcw%'
                      OR LOWER(sc.scheme_name) LIKE '%dividend%'
                      OR LOWER(sc.scheme_name) LIKE '%payout%'
                      OR LOWER(sc.scheme_name) LIKE '%reinvestment%' THEN 'IDCW'
                    ELSE 'Unknown'
                END AS investment_option,
                rl.ref_type AS reference_type,
                rl.ref_category AS reference_category,
                sc.first_nav_date,
                sc.latest_nav_date,
                sc.latest_nav,
                sc.total_observations,
                sc.history_years,
                (sc.latest_nav_date < bb.dataset_max_date - 90) AS is_stale,
                CASE WHEN hn.nav_1m > 0 THEN (sc.latest_nav / hn.nav_1m) - 1.0 ELSE NULL END AS ret_1m,
                CASE WHEN hn.nav_3m > 0 THEN (sc.latest_nav / hn.nav_3m) - 1.0 ELSE NULL END AS ret_3m,
                CASE WHEN hn.nav_6m > 0 THEN (sc.latest_nav / hn.nav_6m) - 1.0 ELSE NULL END AS ret_6m,
                CASE WHEN hn.nav_1y > 0 THEN (sc.latest_nav / hn.nav_1y) - 1.0 ELSE NULL END AS ret_1y,
                CASE
                    WHEN hn.nav_3y > 0 AND DATEDIFF('day', hn.date_3y, sc.latest_nav_date) >= 365
                    THEN POWER(sc.latest_nav / hn.nav_3y, 365.25 / DATEDIFF('day', hn.date_3y, sc.latest_nav_date)) - 1.0
                    ELSE NULL
                END AS cagr_3y,
                CASE
                    WHEN hn.nav_5y > 0 AND DATEDIFF('day', hn.date_5y, sc.latest_nav_date) >= 365
                    THEN POWER(sc.latest_nav / hn.nav_5y, 365.25 / DATEDIFF('day', hn.date_5y, sc.latest_nav_date)) - 1.0
                    ELSE NULL
                END AS cagr_5y,
                CASE
                    WHEN hn.nav_10y > 0 AND DATEDIFF('day', hn.date_10y, sc.latest_nav_date) >= 365
                    THEN POWER(sc.latest_nav / hn.nav_10y, 365.25 / DATEDIFF('day', hn.date_10y, sc.latest_nav_date)) - 1.0
                    ELSE NULL
                END AS cagr_10y,
                rs.ann_volatility,
                rs.max_drawdown
            FROM scheme_core sc
            CROSS JOIN base_bounds bb
            LEFT JOIN horizon_navs hn ON sc.scheme_code = hn.scheme_code
            LEFT JOIN risk_stats rs ON sc.scheme_code = rs.scheme_code
            LEFT JOIN ref_lookup rl ON sc.scheme_code = rl.scheme_code
            ORDER BY sc.scheme_code ASC
        ) TO '{sum_pq}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    # Create persistent views in analytics.duckdb
    conn.execute(f"CREATE OR REPLACE VIEW nav_history AS SELECT * FROM read_parquet('{nav_pq}')")
    conn.execute(f"CREATE OR REPLACE VIEW scheme_summary AS SELECT * FROM read_parquet('{sum_pq}')")

    total_rows, min_d, max_d, total_schemes = conn.execute(
        f"SELECT COUNT(*), MIN(date), MAX(date), COUNT(DISTINCT scheme_code) FROM read_parquet('{nav_pq}')"
    ).fetchone()

    conflicts_cnt = 0
    if CONFLICTS_PARQUET_PATH.exists():
        c_pq = str(CONFLICTS_PARQUET_PATH).replace("\\", "/")
        conflicts_cnt = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{c_pq}')").fetchone()[0]

    anomalies_cnt = 0
    if ANOMALIES_PARQUET_PATH.exists():
        a_pq = str(ANOMALIES_PARQUET_PATH).replace("\\", "/")
        anomalies_cnt = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{a_pq}')").fetchone()[0]

    conn.close()

    metadata = {
        "min_date": min_d.isoformat() if min_d else None,
        "max_date": max_d.isoformat() if max_d else None,
        "last_updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "total_schemes": int(total_schemes),
        "total_rows": int(total_rows),
        "conflicts_count": int(conflicts_cnt),
        "anomalies_count": int(anomalies_cnt),
    }
    with METADATA_JSON_PATH.open("w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    print(f"Refreshed summary for {total_schemes:,} schemes ({total_rows:,} NAV rows).")


if __name__ == "__main__":
    refresh_all_metrics()

