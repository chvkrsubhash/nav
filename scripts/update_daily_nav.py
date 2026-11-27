"""Incrementally fetch latest AMFI NAVs (since last Parquet date) without re-downloading the 4 GB CSV."""

from __future__ import annotations

import argparse
import sys
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

import duckdb
from config import (
    DUCKDB_MEMORY_LIMIT,
    DUCKDB_THREADS,
    NAV_PARQUET_PATH,
    PROCESSED_DIR,
)
from database.schema import load_nav_adjustments
from scripts.refresh_metrics import refresh_all_metrics

AMFI_HISTORY_URL = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?frmdt={frm}&todt={to}"
AMFI_DAILY_URL = "https://www.amfiindia.com/spages/NAVAll.txt"


def _fetch_text(url: str, timeout: int = 45) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; NAVResearch/1.0)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    for enc in ("utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _parse_amfi_lines(text: str, source_tag: str = "AMFI") -> list[tuple[int, str, float, str, str | None, str]]:
    """Parse AMFI semicolon-delimited lines dynamically using the header row."""
    rows: list[tuple[int, str, float, str, str | None, str]] = []
    col_idx: dict[str, int] = {}

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or ";" not in line:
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

        rows.append((scheme_code, parsed_date.isoformat(), nav, scheme_name, isin, source_tag))

    return rows


def update_incremental(from_date: date | None = None, to_date: date | None = None) -> None:
    if not NAV_PARQUET_PATH.exists():
        raise FileNotFoundError(
            f"{NAV_PARQUET_PATH} does not exist. Run scripts/import_data.py first."
        )

    conn = duckdb.connect(database=":memory:")
    conn.execute(f"SET memory_limit='{DUCKDB_MEMORY_LIMIT}'")
    conn.execute(f"SET threads={DUCKDB_THREADS}")

    nav_pq_str = str(NAV_PARQUET_PATH).replace("\\", "/")
    cur_max = conn.execute(f"SELECT MAX(date) FROM read_parquet('{nav_pq_str}')").fetchone()[0]
    print(f"[1/4] Current Parquet max date: {cur_max}")

    start_dt = from_date or (cur_max + timedelta(days=1))
    end_dt = to_date or date.today()

    all_rows: list[tuple[int, str, float, str, str | None, str]] = []

    if start_dt <= end_dt:
        hist_url = AMFI_HISTORY_URL.format(
            frm=start_dt.strftime("%d-%b-%Y"),
            to=end_dt.strftime("%d-%b-%Y"),
        )
        print(f"[2/4] Fetching AMFI range {start_dt} to {end_dt}...")
        try:
            hist_text = _fetch_text(hist_url, timeout=60)
            hist_rows = _parse_amfi_lines(hist_text, "AMFI_HISTORY_INC")
            print(f"      Parsed {len(hist_rows):,} rows from AMFI history endpoint.")
            all_rows.extend(hist_rows)
        except Exception as exc:
            print(f"      History endpoint warning: {exc}")

    print("[2/4] Fetching AMFI daily feed (NAVAll.txt)...")
    try:
        daily_text = _fetch_text(AMFI_DAILY_URL, timeout=45)
        daily_rows = _parse_amfi_lines(daily_text, "AMFI_DAILY")
        print(f"      Parsed {len(daily_rows):,} rows from NAVAll.txt.")
        all_rows.extend(daily_rows)
    except Exception as exc:
        print(f"      Daily feed warning: {exc}")

    if not all_rows:
        print("No new AMFI rows fetched. Existing Parquet left unchanged.")
        conn.close()
        return

    conn.execute(
        """
        CREATE OR REPLACE TEMP TABLE inc_raw(
            scheme_code BIGINT,
            date DATE,
            nav DOUBLE,
            scheme_name VARCHAR,
            isin VARCHAR,
            source VARCHAR
        )
        """
    )
    conn.executemany("INSERT INTO inc_raw VALUES (?, CAST(? AS DATE), ?, ?, ?, ?)", all_rows)

    # Filter out rows already present in nav_history.parquet
    new_count = conn.execute(
        f"""
        SELECT COUNT(*) FROM (
            SELECT DISTINCT scheme_code, date FROM inc_raw
            EXCEPT
            SELECT scheme_code, date FROM read_parquet('{nav_pq_str}')
        )
        """
    ).fetchone()[0]

    if new_count == 0:
        print("Dataset is already up to date (0 new scheme-date rows).")
        conn.close()
        return

    print(f"[3/4] Merging {new_count:,} new scheme-date observations into Parquet...")
    adjustments = load_nav_adjustments()
    conn.execute("CREATE OR REPLACE TEMP TABLE nav_adj(scheme_code BIGINT, effective_date DATE, multiplier DOUBLE)")
    if adjustments:
        adj_values = ", ".join(
            f"({int(a['scheme_code'])}, DATE '{a['effective_date']}', {float(a['multiplier'])})"
            for a in adjustments
        )
        conn.execute(f"INSERT INTO nav_adj VALUES {adj_values}")

    tmp_pq = PROCESSED_DIR / "nav_history_tmp.parquet"
    tmp_pq_str = str(tmp_pq).replace("\\", "/")

    conn.execute(
        f"""
        COPY (
            WITH new_dedup AS (
                SELECT
                    r.scheme_code,
                    r.date,
                    LAST(r.nav ORDER BY r.source) AS nav,
                    LAST(r.scheme_name ORDER BY r.source) AS scheme_name,
                    LAST(r.isin ORDER BY r.isin NULLS FIRST) AS isin,
                    LAST(r.source ORDER BY r.source) AS source
                FROM inc_raw r
                WHERE NOT EXISTS (
                    SELECT 1 FROM read_parquet('{nav_pq_str}') e
                    WHERE e.scheme_code = r.scheme_code AND e.date = r.date
                )
                GROUP BY r.scheme_code, r.date
            ),
            new_adj AS (
                SELECT
                    d.scheme_code,
                    d.date,
                    d.nav,
                    COALESCE(
                        d.nav * (
                            SELECT EXP(SUM(LN(a.multiplier)))
                            FROM nav_adj a
                            WHERE a.scheme_code = d.scheme_code AND d.date < a.effective_date
                        ),
                        d.nav
                    ) AS adjusted_nav,
                    d.scheme_name,
                    d.isin,
                    d.source
                FROM new_dedup d
            )
            SELECT * FROM read_parquet('{nav_pq_str}')
            UNION ALL
            SELECT * FROM new_adj
            ORDER BY scheme_code ASC, date ASC
        ) TO '{tmp_pq_str}' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)
        """
    )
    conn.close()

    tmp_pq.replace(NAV_PARQUET_PATH)
    print("[4/4] Refreshing precomputed scheme metrics & DuckDB views...")
    refresh_all_metrics()
    print("Incremental NAV update complete.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Incrementally update AMFI NAV Parquet without full CSV.")
    parser.add_argument("--from-date", type=date.fromisoformat, default=None)
    parser.add_argument("--to-date", type=date.fromisoformat, default=None)
    args = parser.parse_args()
    update_incremental(args.from_date, args.to_date)


if __name__ == "__main__":
    main()
