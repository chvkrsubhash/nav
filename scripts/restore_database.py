"""Restore processed Parquet/JSON files from the latest incremental backup."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config import BACKUPS_DIR, PROCESSED_DIR


def restore_latest_backup(backup_dir: Path | None = None) -> Path:
    if backup_dir is None:
        candidates = sorted((d for d in BACKUPS_DIR.glob("inc_*") if d.is_dir()), reverse=True)
        if not candidates:
            raise FileNotFoundError("No backup directories found in data/backups/.")
        backup_dir = candidates[0]

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    for fp in backup_dir.glob("*"):
        if fp.is_file():
            shutil.copy2(fp, PROCESSED_DIR / fp.name)
    return backup_dir


if __name__ == "__main__":
    restored = restore_latest_backup()
    print(f"Restored processed data from {restored}")

