"""Validate Indian market index CSV, verify Yahoo Finance tickers, and quarantine invalid indices."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import duckdb
from config import (
    INDEX_CSV_PATH,
    INDEX_MASTER_PARQUET_PATH,
    PROCESSED_DIR,
    QUARANTINE_DIR,
    VALIDATION_DIR,
)

# Verified Yahoo Finance PRI tickers -> canonical index name & classification
VERIFIED_INDEX_TICKERS: dict[str, tuple[str, str]] = {
    "^NSEI": ("Nifty 50", "Broad Market"),
    "^CNX100": ("Nifty 100", "Broad Market"),
    "^CNX200": ("Nifty 200", "Broad Market"),
    "^CRSLDX": ("Nifty 500", "Broad Market"),
    "^BSESN": ("BSE Sensex", "Broad Market"),
    "^NSEBANK": ("Nifty Bank", "Sectoral"),
    "^CNXIT": ("Nifty IT", "Sectoral"),
    "^CNXAUTO": ("Nifty Auto", "Sectoral"),
    "^CNXFMCG": ("Nifty FMCG", "Sectoral"),
    "^CNXPHARMA": ("Nifty Pharma", "Sectoral"),
    "^CNXMETAL": ("Nifty Metal", "Sectoral"),
    "^CNXREALTY": ("Nifty Realty", "Sectoral"),
    "^CNXPSUBANK": ("Nifty PSU Bank", "Sectoral"),
    "^CNXENERGY": ("Nifty Energy", "Thematic"),
    "^CNXINFRA": ("Nifty Infrastructure", "Thematic"),
    "^CNXCONSUM": ("Nifty Consumption", "Thematic"),
    "^CNXMNC": ("Nifty MNC", "Thematic"),
    "^CNXPSE": ("Nifty PSE", "Thematic"),
}

# Known mismatched/unverified tickers that must be quarantined rather than mislabelled
UNVERIFIED_TICKER_REASONS: dict[str, str] = {
    "^NSMIDCP": "Ticker ^NSMIDCP maps to Nifty Midcap 50 on Yahoo Finance, not Nifty Next 50; quarantined pending verified ticker.",
}

MIN_INDEX_OBSERVATIONS = 100


def validate_and_process_indices(csv_path: Path = INDEX_CSV_PATH) -> dict:
    if not csv_path.exists():
        raise FileNotFoundError(f"Index CSV not found: {csv_path}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    VALIDATION_DIR.mkdir(parents=True, exist_ok=True)

    csv_str = str(csv_path).replace("\\", "/")
    out_pq = str(INDEX_MASTER_PARQUET_PATH).replace("\\", "/")
    quar_pq = str(QUARANTINE_DIR / "quarantined_indices.parquet").replace("\\", "/")

    conn = duckdb.connect(":memory:")
    raw_stats = conn.execute(
        f"""
        SELECT index_name, index_id, index_type, source,
               COUNT(*) AS obs,
               COUNT(*) - COUNT(DISTINCT date) AS dup_dates,
               SUM(CASE WHEN index_value IS NULL OR index_value <= 0 THEN 1 ELSE 0 END) AS non_pos,
               MIN(date) AS min_date,
               MAX(date) AS max_date
        FROM read_csv_auto('{csv_str}')
        GROUP BY 1, 2, 3, 4
        ORDER BY 1
        """
    ).fetchall()

    verified_ids = []
    quarantined_report = []
    validated_report = []

    for idx_name, idx_id, idx_type, src, obs, dup_dates, non_pos, min_d, max_d in raw_stats:
        reason = None
        if idx_id in UNVERIFIED_TICKER_REASONS:
            reason = UNVERIFIED_TICKER_REASONS[idx_id]
        elif idx_id not in VERIFIED_INDEX_TICKERS:
            reason = f"Unverified ticker {idx_id} for {idx_name}."
        elif VERIFIED_INDEX_TICKERS[idx_id][0] != idx_name:
            reason = f"Ticker {idx_id} mismatch: expected {VERIFIED_INDEX_TICKERS[idx_id][0]}, got {idx_name}."
        elif obs < MIN_INDEX_OBSERVATIONS:
            reason = f"Insufficient historical observations ({obs} < {MIN_INDEX_OBSERVATIONS})."

        if reason:
            quarantined_report.append({
                "index_name": idx_name,
                "index_id": idx_id,
                "observations": int(obs),
                "min_date": min_d.isoformat() if min_d else None,
                "max_date": max_d.isoformat() if max_d else None,
                "reason": reason,
            })
        else:
            verified_ids.append(idx_id)
            validated_report.append({
                "index_name": idx_name,
                "index_id": idx_id,
                "index_group": VERIFIED_INDEX_TICKERS[idx_id][1],
                "index_type": "PRI",
                "source": src,
                "observations": int(obs),
                "duplicate_dates": int(dup_dates),
                "non_positive_values": int(non_pos),
                "min_date": min_d.isoformat() if min_d else None,
                "max_date": max_d.isoformat() if max_d else None,
            })

    # Write quarantined records
    if quarantined_report:
        q_ids_sql = ", ".join(f"'{q['index_id']}'" for q in quarantined_report)
        conn.execute(
            f"""
            COPY (
                SELECT * FROM read_csv_auto('{csv_str}')
                WHERE index_id IN ({q_ids_sql})
                   OR index_value IS NULL OR index_value <= 0
            ) TO '{quar_pq}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """
        )

    # Write validated PRI index Parquet, deduplicated by (index_id, date)
    v_ids_sql = ", ".join(f"'{vid}'" for vid in verified_ids)
    group_case = " ".join(f"WHEN index_id = '{k}' THEN '{v[1]}'" for k, v in VERIFIED_INDEX_TICKERS.items())
    conn.execute(
        f"""
        COPY (
            SELECT
                date,
                LAST(index_value ORDER BY date) AS index_value,
                ANY_VALUE(index_name) AS index_name,
                index_id,
                'PRI' AS index_type,
                CASE {group_case} ELSE 'Other' END AS index_group,
                ANY_VALUE(source) AS source
            FROM read_csv_auto('{csv_str}')
            WHERE index_id IN ({v_ids_sql})
              AND date IS NOT NULL
              AND index_value IS NOT NULL
              AND index_value > 0
            GROUP BY index_id, date
            ORDER BY index_id ASC, date ASC
        ) TO '{out_pq}' (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    )
    conn.close()

    report = {
        "source_file": str(csv_path.name),
        "validated_count": len(validated_report),
        "quarantined_count": len(quarantined_report),
        "excluded_missing": [
            {"index_name": "Nifty Commodities", "reason": "Download failed / absent from index_price_master.csv"}
        ],
        "validated_indices": validated_report,
        "quarantined_indices": quarantined_report,
        "return_type_note": "All validated Yahoo Finance closing-price series are classified as Price Return Indices (PRI), excluding reinvested dividends.",
    }
    report_path = VALIDATION_DIR / "index_validation_report.json"
    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    print(f"Indices validated: {len(validated_report)}, quarantined: {len(quarantined_report)}")
    return report


if __name__ == "__main__":
    validate_and_process_indices()

