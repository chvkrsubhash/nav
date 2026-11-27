"""Build actual category-wide equal-weighted & median returns and benchmark mapping Parquet files."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import duckdb
from config import (
    BENCHMARK_MAPPING_PARQUET_PATH,
    CATEGORY_RETURNS_PARQUET_PATH,
    DUCKDB_MEMORY_LIMIT,
    DUCKDB_THREADS,
    NAV_PARQUET_PATH,
    PROCESSED_DIR,
    SCHEME_METADATA_PARQUET_PATH,
    VALIDATION_DIR,
)


def build_category_and_benchmark_tables() -> dict:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    VALIDATION_DIR.mkdir(parents=True, exist_ok=True)

    if not NAV_PARQUET_PATH.exists() or not SCHEME_METADATA_PARQUET_PATH.exists():
        raise FileNotFoundError("nav_history.parquet and scheme_metadata.parquet are required.")

    conn = duckdb.connect(":memory:")
    conn.execute(f"SET memory_limit='{DUCKDB_MEMORY_LIMIT}'")
    conn.execute(f"SET threads={DUCKDB_THREADS}")

    nav_pq = str(NAV_PARQUET_PATH).replace("\\", "/")
    meta_pq = str(SCHEME_METADATA_PARQUET_PATH).replace("\\", "/")
    cat_pq = str(CATEGORY_RETURNS_PARQUET_PATH).replace("\\", "/")
    bm_pq = str(BENCHMARK_MAPPING_PARQUET_PATH).replace("\\", "/")

    # 1. Compute actual category-wide monthly returns separately for Direct Growth and Regular Growth
    #    Deduplicate underlying fund via COALESCE(amfi_ssd_fund_id, scheme_code) so variants are never double-counted.
    #    Require >= 3 contributing funds per (plan_mode, category_group, category_sub, year, month).
    conn.execute(
        f"""
        COPY (
            WITH eligible_schemes AS (
                SELECT
                    scheme_code,
                    COALESCE(amfi_ssd_fund_id, scheme_code) AS fund_key,
                    COALESCE(NULLIF(TRIM(category_group), ''), 'Other Scheme') AS category_group,
                    COALESCE(NULLIF(TRIM(category_sub), ''), 'Unclassified') AS category_sub,
                    CASE
                        WHEN LOWER(plan_type) LIKE '%direct%' THEN 'Direct'
                        WHEN LOWER(plan_type) LIKE '%regular%' THEN 'Regular'
                        ELSE 'Other'
                    END AS plan_mode
                FROM read_parquet('{meta_pq}')
                WHERE is_sif = FALSE
                  AND LOWER(COALESCE(investment_option, '')) LIKE '%growth%'
                  AND (LOWER(plan_type) LIKE '%direct%' OR LOWER(plan_type) LIKE '%regular%')
                  AND category_sub IS NOT NULL
                  AND TRIM(category_sub) <> ''
            ),
            -- Pick one representative scheme_code per (plan_mode, category_group, category_sub, fund_key)
            dedup_funds AS (
                SELECT
                    plan_mode,
                    category_group,
                    category_sub,
                    fund_key,
                    MIN(scheme_code) AS scheme_code
                FROM eligible_schemes
                GROUP BY 1, 2, 3, 4
            ),
            monthly_navs AS (
                SELECT
                    f.plan_mode,
                    f.category_group,
                    f.category_sub,
                    f.fund_key,
                    YEAR(n.date) AS yr,
                    MONTH(n.date) AS mo,
                    LAST(n.adjusted_nav ORDER BY n.date) AS end_nav,
                    LAST(n.date ORDER BY n.date) AS end_date
                FROM read_parquet('{nav_pq}') n
                INNER JOIN dedup_funds f ON n.scheme_code = f.scheme_code
                WHERE n.adjusted_nav > 0
                GROUP BY 1, 2, 3, 4, 5, 6
            ),
            fund_monthly_rets AS (
                SELECT
                    plan_mode,
                    category_group,
                    category_sub,
                    fund_key,
                    yr,
                    mo,
                    end_date,
                    (end_nav / LAG(end_nav) OVER (PARTITION BY plan_mode, fund_key ORDER BY yr, mo)) - 1.0 AS monthly_ret,
                    (yr * 12 + mo) - LAG(yr * 12 + mo) OVER (PARTITION BY plan_mode, fund_key ORDER BY yr, mo) AS mo_diff
                FROM monthly_navs
            ),
            agg AS (
                SELECT
                    plan_mode,
                    category_group,
                    category_sub,
                    yr,
                    mo,
                    MAKE_DATE(yr, mo, 1) AS period_date,
                    MAX(end_date) AS last_obs_date,
                    COUNT(*) AS fund_count,
                    AVG(monthly_ret) AS eq_weighted_return,
                    MEDIAN(monthly_ret) AS median_return,
                    SUM(CASE WHEN monthly_ret > 0 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS positive_fund_pct
                FROM fund_monthly_rets
                WHERE mo_diff = 1
                  AND monthly_ret IS NOT NULL
                  AND monthly_ret > -0.95
                  AND monthly_ret < 5.0
                GROUP BY 1, 2, 3, 4, 5
                HAVING COUNT(*) >= 3
            )
            SELECT
                plan_mode,
                category_group,
                category_sub,
                yr,
                mo,
                period_date,
                last_obs_date,
                fund_count,
                eq_weighted_return,
                median_return,
                positive_fund_pct,
                100.0 * EXP(SUM(LN(GREATEST(1.0 + eq_weighted_return, 0.001))) OVER (
                    PARTITION BY plan_mode, category_group, category_sub
                    ORDER BY yr, mo
                )) AS normalized_index
            FROM agg
            ORDER BY plan_mode, category_group, category_sub, yr, mo
        ) TO '{cat_pq}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    cat_rows, cat_count = conn.execute(
        f"SELECT COUNT(*), COUNT(DISTINCT category_sub) FROM read_parquet('{cat_pq}')"
    ).fetchone()

    # 2. Build Benchmark Mapping layer (explicitly distinguishing declared benchmark vs available PRI index)
    conn.execute(
        f"""
        COPY (
            SELECT
                scheme_code,
                scheme_name,
                category_group,
                category_sub,
                declared_benchmark,
                benchmark_tier1_filed,
                benchmark_tier2,
                CASE
                    WHEN declared_benchmark IS NULL OR TRIM(declared_benchmark) = '' THEN NULL
                    WHEN LOWER(declared_benchmark) LIKE '%nifty 500%' THEN '^CRSLDX'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty 200%' THEN '^CNX200'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty 100%' THEN '^CNX100'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty 50%' THEN '^NSEI'
                    WHEN LOWER(declared_benchmark) LIKE '%sensex%' THEN '^BSESN'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty bank%' THEN '^NSEBANK'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty it%' THEN '^CNXIT'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty auto%' THEN '^CNXAUTO'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty fmcg%' THEN '^CNXFMCG'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty pharma%' THEN '^CNXPHARMA'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty metal%' THEN '^CNXMETAL'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty realty%' THEN '^CNXREALTY'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty psu bank%' THEN '^CNXPSUBANK'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty energy%' THEN '^CNXENERGY'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty infra%' THEN '^CNXINFRA'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty consumption%' THEN '^CNXCONSUM'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty mnc%' THEN '^CNXMNC'
                    WHEN LOWER(declared_benchmark) LIKE '%nifty pse%' THEN '^CNXPSE'
                    ELSE NULL
                END AS matched_pri_index_id,
                CASE
                    WHEN declared_benchmark IS NULL OR TRIM(declared_benchmark) = '' THEN 'Unavailable'
                    WHEN LOWER(declared_benchmark) LIKE '%tri%' THEN 'Declared TRI (Only PRI Proxy Available)'
                    ELSE 'Declared Benchmark'
                END AS benchmark_match_status
            FROM read_parquet('{meta_pq}')
        ) TO '{bm_pq}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )
    bm_matched = conn.execute(
        f"SELECT COUNT(*) FROM read_parquet('{bm_pq}') WHERE matched_pri_index_id IS NOT NULL"
    ).fetchone()[0]
    conn.close()

    summary = {
        "category_return_rows": int(cat_rows),
        "distinct_categories": int(cat_count),
        "schemes_with_pri_proxy": int(bm_matched),
    }
    with open(VALIDATION_DIR / "category_build_report.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)

    print(f"Category returns built: {cat_rows:,} rows across {cat_count} categories; {bm_matched:,} schemes mapped to PRI proxy.")
    return summary


if __name__ == "__main__":
    build_category_and_benchmark_tables()

