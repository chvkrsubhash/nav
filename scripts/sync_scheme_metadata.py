"""Track metadata history & refresh scheme_metadata/scheme_details when new local snapshots arrive."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import duckdb
from config import (
    LATEST_META_PARQUET_PATH,
    METADATA_HISTORY_DIR,
    SCHEME_DETAILS_RAW_PATH,
    SCHEME_METADATA_PARQUET_PATH,
)
from scripts.merge_metadata import merge_scheme_metadata
from services.data_source_service import mark_source_success


def sync_scheme_metadata_and_history(dry_run: bool = False) -> dict[str, Any]:
    """Compare existing scheme_metadata.parquet with refreshed snapshot and append changes to metadata_history."""
    METADATA_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    hist_pq = METADATA_HISTORY_DIR / "scheme_metadata_history.parquet"
    snap_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    if not LATEST_META_PARQUET_PATH.exists() and not SCHEME_DETAILS_RAW_PATH.exists():
        return {"source": "scheme_metadata", "status": "Manual update required", "changes_recorded": 0}

    if dry_run:
        return {"source": "scheme_metadata", "status": "Dry run", "changes_recorded": 0}

    prev_exists = SCHEME_METADATA_PARQUET_PATH.exists()
    prev_copy = METADATA_HISTORY_DIR / "_prev_meta_tmp.parquet"
    if prev_exists:
        import shutil
        shutil.copy2(SCHEME_METADATA_PARQUET_PATH, prev_copy)

    report = merge_scheme_metadata()
    changes_count = 0

    conn = duckdb.connect(":memory:")
    cur_pq = str(SCHEME_METADATA_PARQUET_PATH).replace("\\", "/")
    hist_str = str(hist_pq).replace("\\", "/")

    if prev_exists and prev_copy.exists():
        prev_str = str(prev_copy).replace("\\", "/")
        changes_count = conn.execute(
            f"""
            SELECT COUNT(*) FROM (
                SELECT n.scheme_code
                FROM read_parquet('{cur_pq}') n
                LEFT JOIN read_parquet('{prev_str}') p ON n.scheme_code = p.scheme_code
                WHERE p.scheme_code IS NULL
                   OR COALESCE(n.scheme_name, '') <> COALESCE(p.scheme_name, '')
                   OR COALESCE(n.amc, '') <> COALESCE(p.amc, '')
                   OR COALESCE(n.category_sub, '') <> COALESCE(p.category_sub, '')
                   OR COALESCE(n.is_active, TRUE) <> COALESCE(p.is_active, TRUE)
                   OR COALESCE(n.ter_direct, -1) <> COALESCE(p.ter_direct, -1)
                   OR COALESCE(n.aum_cr, -1) <> COALESCE(p.aum_cr, -1)
            )
            """
        ).fetchone()[0]

        if changes_count > 0:
            tmp_h = METADATA_HISTORY_DIR / "_hist_tmp.parquet"
            tmp_h_str = str(tmp_h).replace("\\", "/")
            existing_sql = f"SELECT * FROM read_parquet('{hist_str}') UNION ALL " if hist_pq.exists() else ""
            conn.execute(
                f"""
                COPY (
                    {existing_sql}
                    SELECT
                        n.scheme_code,
                        '{snap_ts}' AS recorded_at,
                        CASE WHEN p.scheme_code IS NULL THEN 'NEW_SCHEME' ELSE 'METADATA_CHANGE' END AS change_type,
                        n.scheme_name, n.amc, n.category_group, n.category_sub,
                        n.plan_type, n.investment_option, n.is_active,
                        n.aum_cr, n.aum_date, n.ter_direct, n.ter_regular, n.ter_date,
                        n.riskometer, n.declared_benchmark
                    FROM read_parquet('{cur_pq}') n
                    LEFT JOIN read_parquet('{prev_str}') p ON n.scheme_code = p.scheme_code
                    WHERE p.scheme_code IS NULL
                       OR COALESCE(n.scheme_name, '') <> COALESCE(p.scheme_name, '')
                       OR COALESCE(n.amc, '') <> COALESCE(p.amc, '')
                       OR COALESCE(n.category_sub, '') <> COALESCE(p.category_sub, '')
                       OR COALESCE(n.is_active, TRUE) <> COALESCE(p.is_active, TRUE)
                       OR COALESCE(n.ter_direct, -1) <> COALESCE(p.ter_direct, -1)
                       OR COALESCE(n.aum_cr, -1) <> COALESCE(p.aum_cr, -1)
                ) TO '{tmp_h_str}' (FORMAT PARQUET, COMPRESSION ZSTD)
                """
            )
            tmp_h.replace(hist_pq)
        prev_copy.unlink(missing_ok=True)
    elif not hist_pq.exists():
        # Initial baseline snapshot from the date synchronization begins operating
        conn.execute(
            f"""
            COPY (
                SELECT
                    scheme_code, '{snap_ts}' AS recorded_at, 'INITIAL_SNAPSHOT' AS change_type,
                    scheme_name, amc, category_group, category_sub,
                    plan_type, investment_option, is_active,
                    aum_cr, aum_date, ter_direct, ter_regular, ter_date,
                    riskometer, declared_benchmark
                FROM read_parquet('{cur_pq}')
            ) TO '{hist_str}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """
        )
        changes_count = report.get("scheme_summary_rows", 0)

    latest_aum = conn.execute(f"SELECT MAX(aum_date) FROM read_parquet('{cur_pq}')").fetchone()[0]
    latest_ter = conn.execute(f"SELECT MAX(ter_date) FROM read_parquet('{cur_pq}')").fetchone()[0]
    conn.close()

    mark_source_success("scheme_universe", latest_obs_date=str(latest_aum or ""), status="Updated")
    mark_source_success("scheme_details", latest_obs_date=str(latest_ter or ""), status="Updated")
    return {
        "source": "scheme_metadata",
        "status": "Updated",
        "updated_schemes": report.get("matched_details_schemes", 0),
        "changes_recorded": int(changes_count),
        "latest_aum_date": latest_aum,
        "latest_ter_date": latest_ter,
    }

