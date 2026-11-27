"""Centralized synchronization lock, report generation (JSON + HTML), and data freshness summary."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from config import (
    INDEX_MASTER_PARQUET_PATH,
    LOGS_DIR,
    METADATA_JSON_PATH,
    NAV_PARQUET_PATH,
    SCHEME_METADATA_PARQUET_PATH,
    SYNC_LOCK_PATH,
    SYNC_REPORTS_DIR,
)
from database.connection import get_connection
from services.data_source_service import load_data_sources


@contextmanager
def acquire_sync_lock() -> Iterator[None]:
    """Exclusive file lock preventing overlapping synchronization executions."""
    SYNC_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    if SYNC_LOCK_PATH.exists():
        raise RuntimeError(f"Synchronization already in progress (lock exists at {SYNC_LOCK_PATH}).")
    SYNC_LOCK_PATH.write_text(f"{os.getpid()}|{datetime.now(timezone.utc).isoformat()}", encoding="utf-8")
    try:
        yield
    finally:
        SYNC_LOCK_PATH.unlink(missing_ok=True)


def write_sync_reports(report: dict[str, Any]) -> tuple[Path, Path]:
    """Write machine-readable JSON and human-readable HTML synchronization reports."""
    SYNC_REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    sync_id = report["sync_id"]

    json_path = SYNC_REPORTS_DIR / f"sync_{sync_id}.json"
    latest_json = SYNC_REPORTS_DIR / "latest_sync_report.json"
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    with open(latest_json, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    html_path = SYNC_REPORTS_DIR / f"sync_{sync_id}.html"
    rows_html = "".join(
        f"<tr><td>{k}</td><td>{v.get('status')}</td><td>{v.get('inserted', v.get('updated_schemes', v.get('validated_indices', '—')))}</td><td>{v.get('latest_observation_date', '—')}</td></tr>"
        for k, v in report.get("sources", {}).items()
    )
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Sync Report {sync_id}</title>
<style>body{{font-family:system-ui,sans-serif;margin:24px;color:#141C24}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #E4E8E2;padding:8px;text-align:left}}th{{background:#F0F2EF}}</style>
</head><body>
<h2>NAV Research — Synchronization Report ({sync_id})</h2>
<p><strong>Status:</strong> {report.get('overall_status')} | <strong>Started:</strong> {report.get('started_at')} | <strong>Completed:</strong> {report.get('completed_at')} | <strong>Duration:</strong> {report.get('duration_seconds')}s</p>
<table><thead><tr><th>Source</th><th>Status</th><th>Records</th><th>Latest Obs Date</th></tr></thead><tbody>{rows_html}</tbody></table>
<p><strong>Backup:</strong> {report.get('backup_path', 'None')}</p>
</body></html>"""
    html_path.write_text(html, encoding="utf-8")
    return json_path, html_path


def get_data_freshness_status() -> dict[str, Any]:
    """Assemble live Data Status & Freshness payload for the About page."""
    reg = load_data_sources()
    latest_report: dict[str, Any] = {}
    latest_fp = SYNC_REPORTS_DIR / "latest_sync_report.json"
    if latest_fp.exists():
        with open(latest_fp, "r", encoding="utf-8") as fh:
            latest_report = json.load(fh)

    meta_json: dict[str, Any] = {}
    if METADATA_JSON_PATH.exists():
        with open(METADATA_JSON_PATH, "r", encoding="utf-8") as fh:
            meta_json = json.load(fh)

    latest_index_date = None
    validated_indices_count = 0
    if INDEX_MASTER_PARQUET_PATH.exists():
        pq = str(INDEX_MASTER_PARQUET_PATH).replace("\\", "/")
        with get_connection(read_only=True) as conn:
            r = conn.execute(f"SELECT MAX(date), COUNT(DISTINCT index_id) FROM read_parquet('{pq}')").fetchone()
            latest_index_date = r[0].isoformat() if r[0] else None
            validated_indices_count = int(r[1])

    latest_aum_date = None
    latest_ter_date = None
    if SCHEME_METADATA_PARQUET_PATH.exists():
        mpq = str(SCHEME_METADATA_PARQUET_PATH).replace("\\", "/")
        with get_connection(read_only=True) as conn:
            r = conn.execute(f"SELECT MAX(aum_date), MAX(ter_date) FROM read_parquet('{mpq}')").fetchone()
            latest_aum_date = r[0]
            latest_ter_date = r[1]

    in_progress = SYNC_LOCK_PATH.exists()
    overall = "Update in progress" if in_progress else latest_report.get("overall_status", "Updated" if NAV_PARQUET_PATH.exists() else "Manual update required")

    return {
        "overall_status": overall,
        "schedule": reg.get("schedule", {"frequency": "daily", "time": "23:30", "timezone": "Asia/Kolkata"}),
        "latest_successful_update": latest_report.get("completed_at") or meta_json.get("last_updated"),
        "latest_nav_date": meta_json.get("max_date"),
        "latest_index_date": latest_index_date,
        "latest_aum_date": latest_aum_date,
        "latest_ter_date": latest_ter_date,
        "validated_indices_count": validated_indices_count,
        "anomalies_count": meta_json.get("anomalies_count", 0),
        "conflicts_count": meta_json.get("conflicts_count", 0),
        "latest_report": latest_report,
        "sources": reg.get("sources", {}),
    }

