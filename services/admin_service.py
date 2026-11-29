"""SQLite-backed admin user management and manual sync audit logging."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from werkzeug.security import check_password_hash, generate_password_hash

from config import (
    ADMIN_DB_PATH,
    ADMIN_DEFAULT_EMAIL,
    ADMIN_DEFAULT_PASSWORD,
    ADMIN_DEFAULT_USERNAME,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    target = Path(db_path or ADMIN_DB_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def init_admin_db(db_path: Path | None = None) -> None:
    """Create admin and sync audit tables in SQLite and seed default admin if empty."""
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                full_name TEXT NOT NULL DEFAULT '',
                role TEXT NOT NULL DEFAULT 'admin',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                last_login_at TEXT
            )
            """
        )
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(admins)").fetchall()}
        if "email" not in cols:
            conn.execute("ALTER TABLE admins ADD COLUMN email TEXT NOT NULL DEFAULT ''")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sync_audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sync_id TEXT,
                triggered_by TEXT NOT NULL,
                source_filter TEXT NOT NULL,
                overall_status TEXT NOT NULL,
                amfi_status TEXT,
                amfi_inserted INTEGER NOT NULL DEFAULT 0,
                amfi_latest_date TEXT,
                metadata_status TEXT,
                indices_status TEXT,
                duration_seconds REAL,
                error_message TEXT,
                report_json TEXT,
                started_at TEXT NOT NULL,
                completed_at TEXT
            )
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0]
        if count == 0:
            conn.execute(
                """
                INSERT INTO admins (username, email, password_hash, full_name, role, is_active, created_at)
                VALUES (?, ?, ?, ?, 'superadmin', 1, ?)
                """,
                (
                    ADMIN_DEFAULT_USERNAME,
                    ADMIN_DEFAULT_EMAIL,
                    generate_password_hash(ADMIN_DEFAULT_PASSWORD),
                    "Platform Administrator",
                    _utc_now(),
                ),
            )
        else:
            conn.execute(
                "UPDATE admins SET email = ? WHERE username = ? AND (email IS NULL OR email = '')",
                (ADMIN_DEFAULT_EMAIL, ADMIN_DEFAULT_USERNAME),
            )
        conn.commit()


def authenticate_admin(username: str, password: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Verify admin credentials (username or email) against SQLite and update last_login_at."""
    clean_user = (username or "").strip()
    if not clean_user or not password:
        return None
    init_admin_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT id, username, email, password_hash, full_name, role, is_active, created_at, last_login_at "
            "FROM admins WHERE username = ? OR LOWER(email) = LOWER(?)",
            (clean_user, clean_user),
        ).fetchone()
        if row is None or not row["is_active"]:
            return None
        if not check_password_hash(row["password_hash"], password):
            return None
        now = _utc_now()
        conn.execute("UPDATE admins SET last_login_at = ? WHERE id = ?", (now, row["id"]))
        conn.commit()
        return {
            "id": row["id"],
            "username": row["username"],
            "email": row["email"],
            "full_name": row["full_name"],
            "role": row["role"],
            "is_active": bool(row["is_active"]),
            "created_at": row["created_at"],
            "last_login_at": now,
        }


def get_admin_by_id(admin_id: int | None, db_path: Path | None = None) -> dict[str, Any] | None:
    """Fetch an active admin profile by ID."""
    if not admin_id:
        return None
    init_admin_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT id, username, email, full_name, role, is_active, created_at, last_login_at "
            "FROM admins WHERE id = ? AND is_active = 1",
            (int(admin_id),),
        ).fetchone()
        if row is None:
            return None
        return dict(row)


def list_admins(db_path: Path | None = None) -> list[dict[str, Any]]:
    """Return all admin accounts without password hashes."""
    init_admin_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, username, email, full_name, role, is_active, created_at, last_login_at "
            "FROM admins ORDER BY id ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def create_admin(
    username: str,
    password: str,
    email: str = "",
    full_name: str = "",
    role: str = "admin",
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Create a new admin user in SQLite."""
    clean_user = (username or "").strip()
    clean_email = (email or "").strip()
    if len(clean_user) < 3:
        raise ValueError("Username must be at least 3 characters.")
    if len(password or "") < 6:
        raise ValueError("Password must be at least 6 characters.")
    init_admin_db(db_path)
    now = _utc_now()
    with _connect(db_path) as conn:
        existing = conn.execute("SELECT id FROM admins WHERE username = ?", (clean_user,)).fetchone()
        if existing is not None:
            raise ValueError(f"Admin username '{clean_user}' already exists.")
        cur = conn.execute(
            """
            INSERT INTO admins (username, email, password_hash, full_name, role, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (clean_user, clean_email, generate_password_hash(password), (full_name or "").strip(), role or "admin", now),
        )
        conn.commit()
        return get_admin_by_id(cur.lastrowid, db_path) or {}


def change_admin_password(
    admin_id: int,
    current_password: str,
    new_password: str,
    db_path: Path | None = None,
) -> tuple[bool, str]:
    """Update an admin's password in SQLite after verifying current password."""
    if len(new_password or "") < 6:
        return False, "New password must be at least 6 characters."
    init_admin_db(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT password_hash FROM admins WHERE id = ? AND is_active = 1", (int(admin_id),)).fetchone()
        if row is None:
            return False, "Admin account not found."
        if not check_password_hash(row["password_hash"], current_password or ""):
            return False, "Current password is incorrect."
        conn.execute(
            "UPDATE admins SET password_hash = ? WHERE id = ?",
            (generate_password_hash(new_password), int(admin_id)),
        )
        conn.commit()
        return True, "Password updated successfully."


def record_sync_audit(
    triggered_by: str,
    source_filter: str,
    report: dict[str, Any],
    db_path: Path | None = None,
) -> int:
    """Persist a data refresh/verification run into SQLite sync_audit_log."""
    init_admin_db(db_path)
    sources = report.get("sources") or {}
    amfi = sources.get("amfi_nav_daily") or {}
    meta = sources.get("scheme_metadata") or {}
    idx = sources.get("indian_indices") or {}

    with _connect(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO sync_audit_log (
                sync_id, triggered_by, source_filter, overall_status,
                amfi_status, amfi_inserted, amfi_latest_date,
                metadata_status, indices_status, duration_seconds,
                error_message, report_json, started_at, completed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report.get("sync_id"),
                triggered_by,
                source_filter,
                report.get("overall_status", "Unknown"),
                amfi.get("status"),
                int(amfi.get("inserted") or 0),
                amfi.get("latest_observation_date"),
                meta.get("status"),
                idx.get("status"),
                report.get("duration_seconds"),
                report.get("error"),
                json.dumps(report, ensure_ascii=False),
                report.get("started_at") or _utc_now(),
                report.get("completed_at") or _utc_now(),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def get_sync_audit_history(limit: int = 20, db_path: Path | None = None) -> list[dict[str, Any]]:
    """Fetch recent manual sync audit records from SQLite."""
    init_admin_db(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, sync_id, triggered_by, source_filter, overall_status,
                   amfi_status, amfi_inserted, amfi_latest_date,
                   metadata_status, indices_status, duration_seconds,
                   error_message, started_at, completed_at
            FROM sync_audit_log
            ORDER BY id DESC
            LIMIT ?
            """,
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]

