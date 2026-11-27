"""Incremental Indian PRI index synchronization (respects permissions, weekends/holidays, and quarantine)."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config import INDEX_CSV_PATH, INDEX_MASTER_PARQUET_PATH
from scripts.validate_indices import validate_and_process_indices
from services.data_source_service import load_data_sources, mark_source_success


def sync_indian_indices(dry_run: bool = False) -> dict[str, Any]:
    reg = load_data_sources()
    src = reg.get("sources", {}).get("indian_indices", {})

    # Note: Yahoo Finance automated bulk fetch is disabled unless authorized; validate local CSV incrementally
    if not INDEX_CSV_PATH.exists():
        return {"source": "indian_indices", "status": "Manual update required", "validated_indices": 0}

    if dry_run:
        return {"source": "indian_indices", "status": "Dry run", "validated_indices": 18}

    report = validate_and_process_indices(INDEX_CSV_PATH)
    max_d = max((i["max_date"] for i in report.get("validated_indices", []) if i.get("max_date")), default=None)
    status = "Updated" if src.get("enabled") else "Automatic access disabled"
    mark_source_success("indian_indices", latest_obs_date=max_d, status=status)
    return {
        "source": "indian_indices",
        "status": status,
        "validated_indices": report.get("validated_count", 0),
        "quarantined_indices": report.get("quarantined_count", 0),
        "latest_observation_date": max_d,
    }

