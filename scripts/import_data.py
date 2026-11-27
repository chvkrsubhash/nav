"""Import, clean, validate, and convert historical AMFI NAV CSV data to compressed Parquet."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import duckdb
from config import (
    ANOMALIES_PARQUET_PATH,
    CONFLICTS_PARQUET_PATH,
    DUCKDB_MEMORY_LIMIT,
    DUCKDB_THREADS,
    NAV_PARQUET_PATH,
    PROCESSED_DIR,
    RAW_CSV_PATH,
)
from database.schema import load_nav_adjustments
from scripts.refresh_metrics import refresh_all_metrics


def import_csv_to_parquet(csv_path: Path) -> None:
    """Stream-process the raw CSV into compressed Parquet files using DuckDB."""
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    csv_str = str(csv_path).replace("\\", "/")
    nav_pq_str = str(NAV_PARQUET_PATH).replace("\\", "/")
    conflicts_pq_str = str(CONFLICTS_PARQUET_PATH).replace("\\", "/")
    anomalies_pq_str = str(ANOMALIES_PARQUET_PATH).replace("\\", "/")

    print(f"[1/5] Reading and validating CSV: {csv_path}")
    conn = duckdb.connect(database=":memory:")
    conn.execute(f"SET memory_limit='{DUCKDB_MEMORY_LIMIT}'")
    conn.execute(f"SET threads={DUCKDB_THREADS}")

    # Create a lazy view over the CSV with explicit types and cleaning
    conn.execute(
        f"""
        CREATE OR REPLACE VIEW raw_nav AS
        SELECT
            TRY_CAST(scheme_code AS BIGINT) AS scheme_code,
            TRY_CAST(date AS DATE) AS date,
            TRY_CAST(nav AS DOUBLE) AS nav,
            TRIM(CAST(scheme_name AS VARCHAR)) AS scheme_name,
            NULLIF(TRIM(CAST(isin AS VARCHAR)), '') AS isin,
            NULLIF(TRIM(CAST(source AS VARCHAR)), '') AS source
        FROM read_csv(
            '{csv_str}',
            header=true,
            delim=',',
            quote='"',
            escape='"',
            ignore_errors=true,
            columns={{
                'scheme_code': 'VARCHAR',
                'date': 'VARCHAR',
                'nav': 'VARCHAR',
                'scheme_name': 'VARCHAR',
                'isin': 'VARCHAR',
                'source': 'VARCHAR'
            }}
        )
        WHERE TRY_CAST(scheme_code AS BIGINT) IS NOT NULL
          AND TRY_CAST(date AS DATE) IS NOT NULL
          AND TRY_CAST(nav AS DOUBLE) IS NOT NULL
          AND TRY_CAST(nav AS DOUBLE) > 0
          AND scheme_name IS NOT NULL
        """
    )

    print("[2/5] Identifying conflicting NAV observations (same scheme_code & date, differing NAV)...")
    conn.execute(
        f"""
        COPY (
            SELECT
                scheme_code,
                date,
                COUNT(*) AS record_count,
                MIN(nav) AS min_nav,
                MAX(nav) AS max_nav,
                ANY_VALUE(scheme_name) AS scheme_name
            FROM raw_nav
            GROUP BY scheme_code, date
            HAVING COUNT(DISTINCT nav) > 1
            ORDER BY scheme_code, date
        ) TO '{conflicts_pq_str}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    print("[3/5] Deduplicating records and applying verified NAV adjustments...")
    adjustments = load_nav_adjustments()
    if adjustments:
        adj_values = ", ".join(
            f"({int(a['scheme_code'])}, DATE '{a['effective_date']}', {float(a['multiplier'])})"
            for a in adjustments
        )
        conn.execute(
            f"CREATE OR REPLACE TEMP TABLE nav_adj(scheme_code BIGINT, effective_date DATE, multiplier DOUBLE)"
        )
        conn.execute(f"INSERT INTO nav_adj VALUES {adj_values}")
    else:
        conn.execute(
            "CREATE OR REPLACE TEMP TABLE nav_adj(scheme_code BIGINT, effective_date DATE, multiplier DOUBLE)"
        )

    # Deduplicate by (scheme_code, date), preserving original nav and computing adjusted_nav
    conn.execute(
        f"""
        COPY (
            WITH dedup AS (
                SELECT
                    scheme_code,
                    date,
                    LAST(nav ORDER BY source NULLS FIRST) AS nav,
                    LAST(scheme_name ORDER BY source NULLS FIRST) AS scheme_name,
                    LAST(isin ORDER BY isin NULLS FIRST) AS isin,
                    LAST(source ORDER BY source NULLS FIRST) AS source
                FROM raw_nav
                GROUP BY scheme_code, date
            )
            SELECT
                d.scheme_code,
                d.date,
                d.nav,
                COALESCE(
                    d.nav * (
                        SELECT EXP(SUM(LN(a.multiplier)))
                        FROM nav_adj a
                        WHERE a.scheme_code = d.scheme_code AND d.date < a.effective_date
                    ),
                    d.nav
                ) AS adjusted_nav,
                d.scheme_name,
                d.isin,
                d.source
            FROM dedup d
            ORDER BY d.scheme_code ASC, d.date ASC
        ) TO '{nav_pq_str}' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)
        """
    )

    print("[4/5] Detecting abnormal NAV changes and possible unit splits...")
    conn.execute(
        f"""
        COPY (
            WITH lagged AS (
                SELECT
                    scheme_code,
                    scheme_name,
                    date,
                    nav,
                    LAG(nav) OVER (PARTITION BY scheme_code ORDER BY date) AS prev_nav,
                    LAG(date) OVER (PARTITION BY scheme_code ORDER BY date) AS prev_date
                FROM read_parquet('{nav_pq_str}')
            )
            SELECT
                scheme_code,
                scheme_name,
                prev_date,
                date,
                prev_nav,
                nav,
                (nav / prev_nav) - 1.0 AS pct_change,
                CASE
                    WHEN (nav / prev_nav) <= 0.25 THEN 'Potential Split / Sharp Drop'
                    ELSE 'Abnormal Surge'
                END AS anomaly_type
            FROM lagged
            WHERE prev_nav > 0
              AND ((nav / prev_nav) - 1.0 > 3.0 OR (nav / prev_nav) - 1.0 < -0.75)
            ORDER BY ABS((nav / prev_nav) - 1.0) DESC
        ) TO '{anomalies_pq_str}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )
    conn.close()

    print("[5/5] Refreshing precomputed scheme metrics and DuckDB database...")
    refresh_all_metrics()
    print("Import completed successfully.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Import AMFI NAV CSV into Parquet & DuckDB.")
    parser.add_argument(
        "--csv",
        type=Path,
        default=RAW_CSV_PATH,
        help=f"Path to source CSV file (default: {RAW_CSV_PATH})",
    )
    args = parser.parse_args()
    import_csv_to_parquet(args.csv)


if __name__ == "__main__":
    main()

