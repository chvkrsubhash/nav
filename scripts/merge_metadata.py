"""Preprocess scheme_details_latest & amfi_nav_master_latest1 and merge metadata by scheme_code."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import duckdb
from config import (
    LATEST_META_PARQUET_PATH,
    PROCESSED_DIR,
    SCHEME_DETAILS_PARQUET_PATH,
    SCHEME_DETAILS_RAW_PATH,
    SCHEME_METADATA_PARQUET_PATH,
    SCHEME_SUMMARY_PARQUET_PATH,
    VALIDATION_DIR,
)


def merge_scheme_metadata() -> dict:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    VALIDATION_DIR.mkdir(parents=True, exist_ok=True)

    if not SCHEME_SUMMARY_PARQUET_PATH.exists():
        raise FileNotFoundError(f"Missing {SCHEME_SUMMARY_PARQUET_PATH}")

    conn = duckdb.connect(":memory:")
    sum_pq = str(SCHEME_SUMMARY_PARQUET_PATH).replace("\\", "/")
    det_pq = str(SCHEME_DETAILS_PARQUET_PATH).replace("\\", "/")
    meta_pq = str(SCHEME_METADATA_PARQUET_PATH).replace("\\", "/")

    # 1. Convert scheme_details_latest.csv(.gz) to Parquet
    details_count = 0
    if SCHEME_DETAILS_RAW_PATH.exists():
        det_raw = str(SCHEME_DETAILS_RAW_PATH).replace("\\", "/")
        conn.execute(
            f"""
            COPY (
                SELECT *
                FROM read_csv_auto('{det_raw}', ignore_errors=true, header=true)
                WHERE TRY_CAST(scheme_code AS BIGINT) IS NOT NULL
                QUALIFY ROW_NUMBER() OVER (PARTITION BY TRY_CAST(scheme_code AS BIGINT) ORDER BY ssd_doc_date DESC NULLS LAST) = 1
            ) TO '{det_pq}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """
        )
        details_count = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{det_pq}')").fetchone()[0]

    # 2. Inspect amfi_nav_master_latest1.parquet
    latest_cols: list[str] = []
    latest_count = 0
    if LATEST_META_PARQUET_PATH.exists():
        lat_pq = str(LATEST_META_PARQUET_PATH).replace("\\", "/")
        latest_cols = [r[0] for r in conn.execute(f"DESCRIBE SELECT * FROM read_parquet('{lat_pq}')").fetchall()]
        latest_count = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{lat_pq}')").fetchone()[0]

    # 3. Left-join 1:1 on scheme_code (preserving all historical schemes, never multiplying rows)
    lat_join = f"LEFT JOIN (SELECT * FROM read_parquet('{str(LATEST_META_PARQUET_PATH).replace(chr(92), '/')}') QUALIFY ROW_NUMBER() OVER (PARTITION BY scheme_code ORDER BY nav_date DESC NULLS LAST) = 1) l ON s.scheme_code = l.scheme_code" if LATEST_META_PARQUET_PATH.exists() else ""
    det_join = f"LEFT JOIN read_parquet('{det_pq}') d ON TRY_CAST(s.scheme_code AS BIGINT) = TRY_CAST(d.scheme_code AS BIGINT)" if SCHEME_DETAILS_PARQUET_PATH.exists() else ""

    conn.execute(
        f"""
        COPY (
            SELECT
                s.scheme_code,
                COALESCE(d.scheme_name, l.scheme_name, s.scheme_name) AS scheme_name,
                d.fund_name_latest,
                COALESCE(d.isin, l.isin, s.isin) AS isin,
                COALESCE(d.isin2, l.isin2) AS isin2,
                COALESCE(d.amc, l.amc, s.fund_house) AS amc,
                COALESCE(d.category_group_clean, l.category_group_clean) AS category_group,
                COALESCE(d.category_sub, l.category_sub, l.category) AS category_sub,
                l.scheme_type,
                COALESCE(d.scheme_plan, l.scheme_plan, s.plan_type) AS plan_type,
                COALESCE(l.scheme_option, s.investment_option) AS investment_option,
                COALESCE(d.is_active, l.is_active, NOT s.is_stale) AS is_active,
                s.is_stale,
                s.first_nav_date,
                s.latest_nav_date,
                s.latest_nav,
                s.total_observations,
                s.history_years,
                s.ret_1m, s.ret_3m, s.ret_6m, s.ret_1y,
                s.cagr_3y, s.cagr_5y, s.cagr_10y,
                s.ann_volatility, s.max_drawdown,
                TRY_CAST(d.amfi_ssd_fund_id AS BIGINT) AS amfi_ssd_fund_id,
                d.fund_dedup_flag,
                TRY_CAST(d.amfi_daily_fund_aum_cr_all_plans AS DOUBLE) AS aum_cr,
                CAST(d.amfi_daily_aum_date AS VARCHAR) AS aum_date,
                TRY_CAST(d.ter_direct AS DOUBLE) AS ter_direct,
                TRY_CAST(d.ter_regular AS DOUBLE) AS ter_regular,
                CAST(d.ter_date AS VARCHAR) AS ter_date,
                COALESCE(d.ssd_riskometer, d.amfi_daily_riskometer) AS riskometer,
                d.ssd_potential_risk_class AS potential_risk_class,
                COALESCE(d.ssd_benchmark_tier1_std, d.amfi_daily_benchmark) AS declared_benchmark,
                d.ssd_benchmark_tier1_filed AS benchmark_tier1_filed,
                d.ssd_benchmark_tier2_std AS benchmark_tier2,
                d.ssd_fund_managers AS fund_managers,
                d.ssd_objective AS objective,
                d.ssd_asset_allocation AS asset_allocation_mandate,
                d.ssd_exit_load AS exit_load,
                TRY_CAST(d.ssd_min_application_amount AS DOUBLE) AS min_application_amount,
                TRY_CAST(d.ssd_min_additional_amount AS DOUBLE) AS min_additional_amount,
                d.ssd_terms_sip AS terms_sip,
                d.ssd_terms_redemption AS terms_redemption,
                CAST(d.ssd_allotment_date AS VARCHAR) AS allotment_date,
                d.ssd_status AS ssd_status,
                d.ssd_sebi_category AS sebi_category,
                d.ssd_fund_type AS ssd_fund_type,
                CASE
                    WHEN REGEXP_MATCHES(LOWER(COALESCE(l.scheme_type, '') || ' ' || COALESCE(d.ssd_fund_type, '') || ' ' || COALESCE(d.category_group_clean, '')), '(^|[^a-z])sif([^a-z]|$)|specialized investment')
                    THEN TRUE
                    ELSE FALSE
                END AS is_sif
            FROM read_parquet('{sum_pq}') s
            {lat_join}
            {det_join}
            ORDER BY s.scheme_code ASC
        ) TO '{meta_pq}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )

    total_meta = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{meta_pq}')").fetchone()[0]
    matched_det = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{meta_pq}') WHERE amfi_ssd_fund_id IS NOT NULL OR aum_cr IS NOT NULL").fetchone()[0]
    sif_count = conn.execute(f"SELECT COUNT(*) FROM read_parquet('{meta_pq}') WHERE is_sif = TRUE").fetchone()[0]
    conn.close()

    report = {
        "scheme_summary_rows": total_meta,
        "latest_parquet_rows": latest_count,
        "latest_parquet_columns": latest_cols,
        "scheme_details_rows": details_count,
        "matched_details_schemes": matched_det,
        "unmatched_details_schemes": total_meta - matched_det,
        "sif_excluded_count": sif_count,
    }
    with open(VALIDATION_DIR / "metadata_validation_report.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    print(f"Merged metadata: {total_meta:,} schemes ({matched_det:,} enriched with scheme_details, {sif_count} SIFs flagged)")
    return report


if __name__ == "__main__":
    merge_scheme_metadata()

