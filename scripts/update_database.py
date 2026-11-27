"""Manual local database update script with backup, validation, and atomic rollback."""

from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config import DATA_DIR, PROCESSED_DIR, VALIDATION_DIR
from scripts.build_category_returns import build_category_and_benchmark_tables
from scripts.merge_metadata import merge_scheme_metadata
from scripts.refresh_metrics import refresh_all_metrics
from scripts.validate_indices import validate_and_process_indices


def update_database() -> None:
    backup_dir = DATA_DIR / "processed_backup"
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    VALIDATION_DIR.mkdir(parents=True, exist_ok=True)

    print("[1/5] Backing up existing processed data...")
    if backup_dir.exists():
        shutil.rmtree(backup_dir)
    shutil.copytree(PROCESSED_DIR, backup_dir)

    try:
        print("[2/5] Validating and processing Indian market indices...")
        idx_report = validate_and_process_indices()

        print("[3/5] Merging scheme universe & detailed scheme metadata...")
        meta_report = merge_scheme_metadata()

        print("[4/5] Building category-wide equal-weighted & median returns + benchmark mapping...")
        cat_report = build_category_and_benchmark_tables()

        print("[5/5] Refreshing DuckDB views & scheme summary...")
        refresh_all_metrics()

        full_report = {
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "status": "success",
            "indices": idx_report,
            "metadata": meta_report,
            "categories": cat_report,
        }
        with open(VALIDATION_DIR / "update_database_report.json", "w", encoding="utf-8") as fh:
            json.dump(full_report, fh, indent=2)

        shutil.rmtree(backup_dir, ignore_errors=True)
        print("Database update completed and validated successfully.")
    except Exception as exc:
        print(f"ERROR during database update: {exc}")
        print("Restoring previous working processed database from backup...")
        if backup_dir.exists():
            shutil.rmtree(PROCESSED_DIR, ignore_errors=True)
            shutil.copytree(backup_dir, PROCESSED_DIR)
            shutil.rmtree(backup_dir, ignore_errors=True)
        raise


if __name__ == "__main__":
    update_database()

