"""Memory-conscious DuckDB connection management."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator
import duckdb

from config import DUCKDB_MEMORY_LIMIT, DUCKDB_PATH, DUCKDB_THREADS, NAV_PARQUET_PATH, SCHEME_SUMMARY_PARQUET_PATH


def is_database_ready() -> bool:
    """Check whether processed Parquet files exist and are queryable."""
    return NAV_PARQUET_PATH.exists() and SCHEME_SUMMARY_PARQUET_PATH.exists()


@contextmanager
def get_connection(read_only: bool = True) -> Iterator[duckdb.DuckDBPyConnection]:
    """Yield a configured DuckDB connection with bounded memory and threads."""
    if read_only and DUCKDB_PATH.exists():
        conn = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    else:
        DUCKDB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = duckdb.connect(str(DUCKDB_PATH), read_only=False)
    try:
        conn.execute(f"SET memory_limit='{DUCKDB_MEMORY_LIMIT}'")
        conn.execute(f"SET threads={DUCKDB_THREADS}")
        yield conn
    finally:
        conn.close()

