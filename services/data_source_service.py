"""Data source registry management with persistence and suspension rules."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from config import DATA_SOURCES_PATH

MAX_CONSECUTIVE_FAILURES = 3


def load_data_sources() -> dict[str, Any]:
    if not DATA_SOURCES_PATH.exists():
        return {"schedule": {"frequency": "daily", "time": "23:30", "timezone": "Asia/Kolkata"}, "sources": {}}
    with open(DATA_SOURCES_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


def save_data_sources(registry: dict[str, Any]) -> None:
    DATA_SOURCES_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DATA_SOURCES_PATH, "w", encoding="utf-8") as fh:
        json.dump(registry, fh, indent=2)


def mark_source_success(
    source_key: str,
    latest_obs_date: str | None = None,
    status: str = "Updated",
    etag: str | None = None,
    last_modified: str | None = None,
) -> None:
    reg = load_data_sources()
    src = reg.get("sources", {}).get(source_key)
    if not src:
        return
    src["last_successful_sync"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if latest_obs_date:
        src["latest_observation_date"] = latest_obs_date
    if etag is not None:
        src["etag"] = etag
    if last_modified is not None:
        src["last_modified"] = last_modified
    src["consecutive_failures"] = 0
    src["suspended"] = False
    src["status"] = status
    save_data_sources(reg)


def mark_source_failure(source_key: str, status: str = "Update failed") -> None:
    reg = load_data_sources()
    src = reg.get("sources", {}).get(source_key)
    if not src:
        return
    src["consecutive_failures"] = int(src.get("consecutive_failures", 0)) + 1
    if src["consecutive_failures"] >= MAX_CONSECUTIVE_FAILURES:
        src["suspended"] = True
        src["status"] = "Automatic access disabled"
    else:
        src["status"] = status
    save_data_sources(reg)

