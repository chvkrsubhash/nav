"""Validate processed Parquet dataset, anomalies, conflicts, and reference fund mappings."""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import duckdb
from config import (
    ANOMALIES_PARQUET_PATH,
    CONFLICTS_PARQUET_PATH,
    NAV_PARQUET_PATH,
    SCHEME_SUMMARY_PARQUET_PATH,
)
from database.schema import load_reference_funds


def validate_dataset() -> dict:
    """Run validation checks on the processed dataset and return a summary report."""
    if not NAV_PARQUET_PATH.exists() or not SCHEME_SUMMARY_PARQUET_PATH.exists():
        print("ERROR: Processed Parquet files not found. Run scripts/import_data.py first.")
        return {"ok": False}

    conn = duckdb.connect(database=":memory:")
    nav_pq = str(NAV_PARQUET_PATH).replace("\\", "/")
    sum_pq = str(SCHEME_SUMMARY_PARQUET_PATH).replace("\\", "/")

    total_rows, min_d, max_d, distinct_schemes = conn.execute(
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

    # Validate reference funds
    ref_map = load_reference_funds()
    all_ref_codes = {code: (ftype, cat) for ftype, cats in ref_map.items() for cat, code in cats.items()}
    placeholders = ",".join(["?"] * len(all_ref_codes))
    found_rows = conn.execute(
        f"SELECT scheme_code, scheme_name FROM read_parquet('{sum_pq}') WHERE scheme_code IN ({placeholders})",
        list(all_ref_codes.keys()),
    ).fetchall()
    found_codes = {int(r[0]): r[1] for r in found_rows}
    missing_refs = [
        {"scheme_code": c, "type": ft, "category": cat}
        for c, (ft, cat) in all_ref_codes.items()
        if c not in found_codes
    ]
    conn.close()

    print(f"Dataset Rows       : {total_rows:,}")
    print(f"Distinct Schemes   : {distinct_schemes:,}")
    print(f"Date Coverage      : {min_d} to {max_d}")
    print(f"Conflicting Records: {conflicts_cnt:,}")
    print(f"Abnormal NAV Jumps : {anomalies_cnt:,}")
    print(f"Reference Funds    : {len(found_codes)}/{len(all_ref_codes)} validated")
    if missing_refs:
        print("Missing Reference Codes:", missing_refs)

    return {
        "ok": True,
        "total_rows": total_rows,
        "distinct_schemes": distinct_schemes,
        "min_date": str(min_d),
        "max_date": str(max_d),
        "conflicts_count": conflicts_cnt,
        "anomalies_count": anomalies_cnt,
        "reference_found": len(found_codes),
        "reference_total": len(all_ref_codes),
        "missing_references": missing_refs,
    }


if __name__ == "__main__":
    validate_dataset()

