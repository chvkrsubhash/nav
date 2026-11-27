"""Incremental database backup and retention management."""

from __future__ import annotations

import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config import BACKUPS_DIR, PROCESSED_DIR


def create_incremental_backup(include_nav_parquet: bool = False, retention_days: int = 14) -> Path:
    """Create a timestamped backup of lightweight processed metadata/summaries (and nav_history only when requested)."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest = BACKUPS_DIR / f"inc_{ts}"
    dest.mkdir(parents=True, exist_ok=True)

    for fp in PROCESSED_DIR.glob("*"):
        if fp.is_dir():
            continue
        if fp.name == "nav_history.parquet" and not include_nav_parquet:
            continue
        shutil.copy2(fp, dest / fp.name)

    # Prune backups older than retention_days
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    for bdir in BACKUPS_DIR.glob("inc_*"):
        if bdir.is_dir():
            mtime = datetime.fromtimestamp(bdir.stat().st_mtime, tz=timezone.utc)
            if mtime < cutoff:
                shutil.rmtree(bdir, ignore_errors=True)

    return dest


if __name__ == "__main__":
    p = create_incremental_backup(include_nav_parquet=False)
    print(f"Incremental backup created at {p}")

