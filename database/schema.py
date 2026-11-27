"""Schema helpers, reference fund configuration, and dataset metadata access."""

from __future__ import annotations

import json
from typing import Any

from config import METADATA_JSON_PATH, NAV_ADJUSTMENTS_PATH, REFERENCE_FUNDS_PATH


def load_reference_funds() -> dict[str, dict[str, int]]:
    """Load provisional reference fund scheme-code mappings from JSON."""
    if not REFERENCE_FUNDS_PATH.exists():
        return {}
    with REFERENCE_FUNDS_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_nav_adjustments() -> list[dict[str, Any]]:
    """Load verified NAV unit-split adjustment mappings from JSON."""
    if not NAV_ADJUSTMENTS_PATH.exists():
        return []
    with NAV_ADJUSTMENTS_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("adjustments", [])


def load_dataset_metadata() -> dict[str, Any]:
    """Load dataset coverage and last-import metadata."""
    if not METADATA_JSON_PATH.exists():
        return {
            "available": False,
            "min_date": None,
            "max_date": None,
            "last_updated": None,
            "total_schemes": 0,
            "total_rows": 0,
            "anomalies_count": 0,
            "conflicts_count": 0,
        }
    with METADATA_JSON_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)
    data["available"] = True
    return data

