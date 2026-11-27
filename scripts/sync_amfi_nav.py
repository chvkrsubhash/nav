"""Consolidated daily AMFI NAV synchronization (NAVAll.txt -> staging -> validated Parquet)."""

from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import duckdb
from config import (
    DUCKDB_MEMORY_LIMIT,
    DUCKDB_THREADS,
    NAV_PARQUET_PATH,
    PROCESSED_DIR,
    STAGING_DIR,
    VALIDATION_DIR,
)
from database.schema import load_nav_adjustments
from services.data_source_service import load_data_sources, mark_source_failure, mark_source_success
from services.http_client import responsible_fetch


def parse_amfi_navall(text: str) -> list[tuple[int, str, float, str, str | None, str, str, str]]:
    """Parse AMFI NAVAll.txt capturing scheme_code, date, nav, scheme_name, isin, amc, category, source."""
    rows: list[tuple[int, str, float, str, str | None, str, str, str]] = []
    col_idx: dict[str, int] = {}
    current_category = ""
    current_amc = ""

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if ";" not in line:
            # AMFI section headers: Category line (often has parentheses) or AMC line
            if "(" in line and ")" in line and "mutual fund" not in line.lower():
                current_category = line
            else:
                current_amc = line
            continue

        parts = [p.strip() for p in line.split(";")]
        if parts[0].lower().startswith("scheme code"):
            col_idx = {}
            for i, h in enumerate(parts):
                hl = h.lower()
                if "scheme code" in hl:
                    col_idx["code"] = i
                elif "scheme name" in hl or "nav name" in hl:
                    col_idx["name"] = i
                elif hl == "plan":
                    col_idx["plan"] = i
                elif hl == "option":
                    col_idx["option"] = i
                elif "isin" in hl and "payout" in hl:
                    col_idx["isin1"] = i
                elif "isin" in hl and "reinvest" in hl:
                    col_idx["isin2"] = i
                elif "net asset value" in hl:
                    col_idx["nav"] = i
                elif hl == "date":
                    col_idx["date"] = i
            continue

        if not col_idx or "code" not in col_idx or "nav" not in col_idx or "date" not in col_idx:
            continue

        try:
            scheme_code = int(parts[col_idx["code"]])
        except (ValueError, IndexError):
            continue

        max_req = max(col_idx["name"], col_idx["nav"], col_idx["date"])
        if len(parts) <= max_req:
            continue

        scheme_name = parts[col_idx["name"]]
        plan = parts[col_idx["plan"]] if "plan" in col_idx and len(parts) > col_idx["plan"] else ""
        option = parts[col_idx["option"]] if "option" in col_idx and len(parts) > col_idx["option"] else ""
        if plan and plan.lower() not in scheme_name.lower():
            scheme_name = f"{scheme_name} - {plan}"
        if option and option.lower() not in scheme_name.lower():
            scheme_name = f"{scheme_name} - {option}"

        isin1 = parts[col_idx["isin1"]] if "isin1" in col_idx and len(parts) > col_idx["isin1"] else ""
        isin2 = parts[col_idx["isin2"]] if "isin2" in col_idx and len(parts) > col_idx["isin2"] else ""
        isin = isin1 if isin1 not in ("", "-", "N.A.", "NA") else (isin2 if isin2 not in ("", "-", "N.A.", "NA") else None)

        nav_str = parts[col_idx["nav"]]
        date_str = parts[col_idx["date"]]
        if not scheme_name or not nav_str or nav_str.upper() in ("N.A.", "NA", "-"):
            continue
        try:
            nav = float(nav_str)
        except ValueError:
            continue
        if nav <= 0:
            continue

        parsed_date: date | None = None
        for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                parsed_date = datetime.strptime(date_str, fmt).date()
                break
            except ValueError:
                continue
        if parsed_date is None:
            continue

        rows.append((scheme_code, parsed_date.isoformat(), nav, scheme_name, isin, current_amc, current_category, "AMFI_DAILY"))

    return rows


def sync_amfi_nav(dry_run: bool = False) -> dict[str, Any]:
    reg = load_data_sources()
    src = reg.get("sources", {}).get("amfi_nav_daily", {})
    if not src.get("enabled", True) or src.get("suspended", False):
        return {"source": "amfi_nav_daily", "status": "Automatic access disabled", "inserted": 0, "corrected": 0}

    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    VALIDATION_DIR.mkdir(parents=True, exist_ok=True)

    urls = [u for u in (src.get("url"), src.get("fallback_url")) if u]
    res = None
    last_err = None
    for u in urls:
        try:
            res = responsible_fetch(
                u,
                timeout=35,
                max_retries=2,
                max_bytes=int(src.get("max_download_mb", 25)) * 1024 * 1024,
                etag=src.get("etag"),
                last_modified=src.get("last_modified"),
                rate_limit_seconds=float(src.get("rate_limit_seconds", 5)),
            )
            break
        except PermissionError as exc:
            mark_source_failure("amfi_nav_daily", "Automatic access disabled")
            return {"source": "amfi_nav_daily", "status": "Automatic access disabled", "error": str(exc), "inserted": 0}
        except Exception as exc:
            last_err = exc

    if res is None:
        mark_source_failure("amfi_nav_daily", "Update failed")
        return {"source": "amfi_nav_daily", "status": "Update failed", "error": str(last_err), "inserted": 0}

    if res.not_modified:
        mark_source_success("amfi_nav_daily", status="No new data available")
        return {"source": "amfi_nav_daily", "status": "No new data available", "inserted": 0, "corrected": 0}

    text = res.content.decode("utf-8", errors="replace")
    staged_file = STAGING_DIR / "NAVAll_staged.txt"
    staged_file.write_text(text, encoding="utf-8")

    parsed = parse_amfi_navall(text)
    if not parsed:
        mark_source_failure("amfi_nav_daily", "Update failed")
        return {"source": "amfi_nav_daily", "status": "Update failed", "error": "Parsed 0 valid rows from NAVAll.txt", "inserted": 0}

    max_feed_date = max(r[1] for r in parsed)
    conn = duckdb.connect(":memory:")
    conn.execute(f"SET memory_limit='{DUCKDB_MEMORY_LIMIT}'")
    conn.execute(f"SET threads={DUCKDB_THREADS}")

    conn.execute("CREATE OR REPLACE TEMP TABLE stg_nav(scheme_code BIGINT, date DATE, nav DOUBLE, scheme_name VARCHAR, isin VARCHAR, amc VARCHAR, category VARCHAR, source VARCHAR)")
    conn.executemany("INSERT INTO stg_nav VALUES (?, CAST(? AS DATE), ?, ?, ?, ?, ?, ?)", parsed)

    nav_pq = str(NAV_PARQUET_PATH).replace("\\", "/")
    new_cnt = conn.execute(
        f"""
        SELECT COUNT(*) FROM (
            SELECT DISTINCT scheme_code, date FROM stg_nav
            EXCEPT
            SELECT scheme_code, date FROM read_parquet('{nav_pq}')
        )
        """
    ).fetchone()[0]

    # Audit any differing NAVs for existing (scheme_code, date) without overwriting historical NAVs silently
    corr_rows = conn.execute(
        f"""
        SELECT s.scheme_code, s.date, e.nav AS existing_nav, s.nav AS feed_nav, s.scheme_name
        FROM stg_nav s
        INNER JOIN read_parquet('{nav_pq}') e
          ON s.scheme_code = e.scheme_code AND s.date = e.date
        WHERE ABS(s.nav - e.nav) > 1e-6
        """
    ).fetchall()

    if corr_rows and not dry_run:
        corr_pq = str(VALIDATION_DIR / "nav_corrections_audit.parquet").replace("\\", "/")
        conn.execute(
            f"""
            COPY (
                SELECT s.scheme_code, s.date, e.nav AS existing_nav, s.nav AS feed_nav,
                       s.scheme_name, CURRENT_TIMESTAMP AS detected_at
                FROM stg_nav s
                INNER JOIN read_parquet('{nav_pq}') e
                  ON s.scheme_code = e.scheme_code AND s.date = e.date
                WHERE ABS(s.nav - e.nav) > 1e-6
            ) TO '{corr_pq}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """
        )

    if dry_run or new_cnt == 0:
        conn.close()
        status = "No new data available" if new_cnt == 0 else "Dry run"
        if not dry_run:
            mark_source_success("amfi_nav_daily", latest_obs_date=max_feed_date, status=status, etag=res.etag, last_modified=res.last_modified)
        return {
            "source": "amfi_nav_daily",
            "status": status,
            "downloaded_rows": len(parsed),
            "inserted": 0 if dry_run else int(new_cnt),
            "would_insert": int(new_cnt) if dry_run else None,
            "corrected_flagged": len(corr_rows),
            "latest_observation_date": max_feed_date,
        }

    adjustments = load_nav_adjustments()
    conn.execute("CREATE OR REPLACE TEMP TABLE nav_adj(scheme_code BIGINT, effective_date DATE, multiplier DOUBLE)")
    if adjustments:
        vals = ", ".join(f"({int(a['scheme_code'])}, DATE '{a['effective_date']}', {float(a['multiplier'])})" for a in adjustments)
        conn.execute(f"INSERT INTO nav_adj VALUES {vals}")

    tmp_pq = PROCESSED_DIR / "nav_history_sync_tmp.parquet"
    tmp_pq_str = str(tmp_pq).replace("\\", "/")
    conn.execute(
        f"""
        COPY (
            WITH new_dedup AS (
                SELECT r.scheme_code, r.date,
                       LAST(r.nav) AS nav, LAST(r.scheme_name) AS scheme_name,
                       LAST(r.isin ORDER BY r.isin NULLS FIRST) AS isin, LAST(r.source) AS source
                FROM stg_nav r
                WHERE NOT EXISTS (
                    SELECT 1 FROM read_parquet('{nav_pq}') e
                    WHERE e.scheme_code = r.scheme_code AND e.date = r.date
                )
                GROUP BY r.scheme_code, r.date
            ),
            new_adj AS (
                SELECT d.scheme_code, d.date, d.nav,
                       COALESCE(d.nav * (SELECT EXP(SUM(LN(a.multiplier))) FROM nav_adj a WHERE a.scheme_code = d.scheme_code AND d.date < a.effective_date), d.nav) AS adjusted_nav,
                       d.scheme_name, d.isin, d.source
                FROM new_dedup d
            )
            SELECT * FROM read_parquet('{nav_pq}')
            UNION ALL
            SELECT * FROM new_adj
            ORDER BY scheme_code ASC, date ASC
        ) TO '{tmp_pq_str}' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)
        """
    )
    conn.close()
    tmp_pq.replace(NAV_PARQUET_PATH)

    mark_source_success("amfi_nav_daily", latest_obs_date=max_feed_date, status="Updated", etag=res.etag, last_modified=res.last_modified)
    return {
        "source": "amfi_nav_daily",
        "status": "Updated",
        "downloaded_rows": len(parsed),
        "inserted": int(new_cnt),
        "corrected_flagged": len(corr_rows),
        "latest_observation_date": max_feed_date,
    }

