"""Application configuration for the Mutual Fund Analytics & Research Platform."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("MF_DATA_DIR", str(BASE_DIR / "data")))
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

# Default raw CSV path: check data/raw first, then parent workspace CSV
_PARENT_CSV = BASE_DIR.parent / "amfi_nav_master.csv"
_LOCAL_RAW_CSV = RAW_DIR / "amfi_nav_master.csv"
DEFAULT_RAW_CSV = _LOCAL_RAW_CSV if _LOCAL_RAW_CSV.exists() else _PARENT_CSV

RAW_CSV_PATH = Path(os.environ.get("MF_RAW_CSV_PATH", str(DEFAULT_RAW_CSV)))
NAV_PARQUET_PATH = PROCESSED_DIR / "nav_history.parquet"
SCHEME_SUMMARY_PARQUET_PATH = PROCESSED_DIR / "scheme_summary.parquet"
SCHEME_METADATA_PARQUET_PATH = PROCESSED_DIR / "scheme_metadata.parquet"
SCHEME_DETAILS_PARQUET_PATH = PROCESSED_DIR / "scheme_details.parquet"
INDEX_MASTER_PARQUET_PATH = PROCESSED_DIR / "indian_index_master.parquet"
CATEGORY_RETURNS_PARQUET_PATH = PROCESSED_DIR / "category_returns.parquet"
BENCHMARK_MAPPING_PARQUET_PATH = PROCESSED_DIR / "benchmark_mapping.parquet"
ANOMALIES_PARQUET_PATH = PROCESSED_DIR / "nav_anomalies.parquet"
CONFLICTS_PARQUET_PATH = PROCESSED_DIR / "nav_conflicts.parquet"
METADATA_JSON_PATH = PROCESSED_DIR / "dataset_metadata.json"
DUCKDB_PATH = Path(os.environ.get("MF_DUCKDB_PATH", str(DATA_DIR / "analytics.duckdb")))
QUARANTINE_DIR = DATA_DIR / "quarantine"
VALIDATION_DIR = DATA_DIR / "validation"
STAGING_DIR = DATA_DIR / "staging"
BACKUPS_DIR = DATA_DIR / "backups"
METADATA_HISTORY_DIR = PROCESSED_DIR / "metadata_history"
LOGS_DIR = BASE_DIR / "logs"
SYNC_REPORTS_DIR = LOGS_DIR / "sync_reports"
SYNC_LOCK_PATH = DATA_DIR / "sync.lock"
SYNC_TIMEZONE = os.environ.get("MF_SYNC_TIMEZONE", "Asia/Kolkata")
SYNC_SCHEDULE_TIME = os.environ.get("MF_SYNC_TIME", "09:45")

# Newly supplied raw datasets (check data/raw first, then parent workspace)
def _resolve_input(filename: str, fallback: str | None = None) -> Path:
    for cand in (RAW_DIR / filename, BASE_DIR.parent / filename):
        if cand.exists():
            return cand
    if fallback:
        for cand in (RAW_DIR / fallback, BASE_DIR.parent / fallback):
            if cand.exists():
                return cand
    return RAW_DIR / filename

LATEST_META_PARQUET_PATH = _resolve_input("amfi_nav_master_latest1.parquet")
SCHEME_DETAILS_RAW_PATH = _resolve_input("scheme_details_latest.csv.gz", "scheme_details_latest.csv")
INDEX_CSV_PATH = _resolve_input("index_price_master.csv")

CONFIG_DIR = BASE_DIR / "configuration"
DATA_SOURCES_PATH = CONFIG_DIR / "data_sources.json"
REFERENCE_FUNDS_PATH = CONFIG_DIR / "reference_funds.json"
NAV_ADJUSTMENTS_PATH = CONFIG_DIR / "nav_adjustments.json"

# Financial calculation constants
RISK_FREE_RATE_ANNUAL = 0.06  # Disclosed illustrative 6% annual risk-free rate
TRADING_DAYS_PER_YEAR = 252
DAYS_PER_YEAR = 365.25
MIN_CAGR_DAYS = 365
DEFAULT_INITIAL_INVESTMENT = 10000.0
MAX_COMPARISON_FUNDS = 7

# Performance & memory limits (for 8 GB RAM environment)
DUCKDB_MEMORY_LIMIT = os.environ.get("MF_DUCKDB_MEMORY_LIMIT", "2GB")
DUCKDB_THREADS = int(os.environ.get("MF_DUCKDB_THREADS", "4"))
CHART_MAX_POINTS = 1500
SCREENER_PAGE_SIZE = 50
MAX_QUERY_LIMIT = 5000

# Application metadata
APP_VERSION = "1.0.0"
SECRET_KEY = os.environ.get("MF_SECRET_KEY", "local-research-analytics-key-change-in-prod")
DEBUG_MODE = os.environ.get("MF_DEBUG", "false").lower() == "true"

# Admin authentication & SQLite store
ADMIN_DB_PATH = Path(os.environ.get("MF_ADMIN_DB_PATH", str(DATA_DIR / "admin.db")))
ADMIN_DEFAULT_USERNAME = os.environ.get("MF_ADMIN_USERNAME", "admin")
ADMIN_DEFAULT_EMAIL = os.environ.get("MF_ADMIN_EMAIL", "chsubhashlabworks@gmail.com")
ADMIN_DEFAULT_PASSWORD = os.environ.get("MF_ADMIN_PASSWORD", "vkradmin@2026")

