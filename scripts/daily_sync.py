"""Centralized daily synchronization CLI for NAV Research.

Usage:
    python scripts/daily_sync.py
    python scripts/daily_sync.py --source amfi
    python scripts/daily_sync.py --source indices
    python scripts/daily_sync.py --validate-only
    python scripts/daily_sync.py --dry-run
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config import LOGS_DIR, NAV_PARQUET_PATH, SCHEME_METADATA_PARQUET_PATH
from scripts.backup_database import create_incremental_backup
from scripts.build_category_returns import build_category_and_benchmark_tables
from scripts.refresh_metrics import refresh_all_metrics
from scripts.restore_database import restore_latest_backup
from scripts.sync_amfi_nav import sync_amfi_nav
from scripts.sync_indices import sync_indian_indices
from scripts.sync_scheme_metadata import sync_scheme_metadata_and_history
from services.sync_service import acquire_sync_lock, write_sync_reports


def _setup_logger() -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("nav_research_sync")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fh = logging.FileHandler(LOGS_DIR / "daily_sync.log", encoding="utf-8")
        sh = logging.StreamHandler(sys.stdout)
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
        fh.setFormatter(fmt)
        sh.setFormatter(fmt)
        logger.addHandler(fh)
        logger.addHandler(sh)
    return logger


def run_sync(source: str = "all", validate_only: bool = False, dry_run: bool = False) -> dict:
    logger = _setup_logger()
    t0 = time.time()
    sync_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    started_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    report: dict = {
        "sync_id": sync_id,
        "started_at": started_at,
        "mode": "validate-only" if validate_only else ("dry-run" if dry_run else "live"),
        "source_filter": source,
        "sources": {},
        "overall_status": "Update in progress",
    }

    with acquire_sync_lock():
        logger.info(f"Starting synchronization {sync_id} (source={source}, dry_run={dry_run}, validate_only={validate_only})")
        backup_dir = None
        if not dry_run and not validate_only:
            backup_dir = create_incremental_backup(include_nav_parquet=False)
            report["backup_path"] = str(backup_dir)

        try:
            if validate_only:
                if not NAV_PARQUET_PATH.exists():
                    raise FileNotFoundError(f"Missing {NAV_PARQUET_PATH}")
                report["sources"]["validation"] = {"status": "Updated", "nav_exists": True, "metadata_exists": SCHEME_METADATA_PARQUET_PATH.exists()}
                report["overall_status"] = "Updated"
            else:
                amfi_inserted = 0
                if source in ("all", "amfi"):
                    amfi_res = sync_amfi_nav(dry_run=dry_run)
                    report["sources"]["amfi_nav_daily"] = amfi_res
                    amfi_inserted = int(amfi_res.get("inserted") or 0)

                if source in ("all", "metadata"):
                    meta_res = sync_scheme_metadata_and_history(dry_run=dry_run)
                    report["sources"]["scheme_metadata"] = meta_res

                if source in ("all", "indices"):
                    idx_res = sync_indian_indices(dry_run=dry_run)
                    report["sources"]["indian_indices"] = idx_res

                # Rebuild derived summary & category analytics when new NAVs were inserted
                if not dry_run and amfi_inserted > 0:
                    logger.info(f"Rebuilding scheme summary & category returns after {amfi_inserted} new NAV rows...")
                    refresh_all_metrics()
                    build_category_and_benchmark_tables()

                statuses = {v.get("status") for v in report["sources"].values()}
                if "Update failed" in statuses:
                    report["overall_status"] = "Partial update" if len(statuses) > 1 else "Update failed"
                elif "Updated" in statuses:
                    report["overall_status"] = "Updated"
                elif dry_run:
                    report["overall_status"] = "Dry run"
                else:
                    report["overall_status"] = "No new data available"
        except Exception as exc:
            logger.exception("Synchronization failed; rolling back.")
            report["overall_status"] = "Update failed"
            report["error"] = str(exc)
            if backup_dir is not None and not dry_run:
                restore_latest_backup(backup_dir)

        report["completed_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        report["duration_seconds"] = round(time.time() - t0, 2)
        if not dry_run:
            write_sync_reports(report)
        logger.info(f"Synchronization {sync_id} finished: {report['overall_status']} ({report['duration_seconds']}s)")

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="NAV Research Centralized Daily Data Synchronization.")
    parser.add_argument("--source", choices=["all", "amfi", "indices", "metadata"], default="all")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    run_sync(source=args.source, validate_only=args.validate_only, dry_run=args.dry_run)


if __name__ == "__main__":
    main()

