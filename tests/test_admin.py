"""Tests for SQLite-backed admin authentication, manual refresh trigger, and sync verification."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

import app as app_module
import config
import routes.admin as admin_routes
import services.admin_service as admin_service


@pytest.fixture()
def admin_client(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "admin.db"
    monkeypatch.setattr(config, "ADMIN_DB_PATH", db_path)
    monkeypatch.setattr(admin_service, "ADMIN_DB_PATH", db_path)
    monkeypatch.setattr(admin_service, "ADMIN_DEFAULT_USERNAME", "admin")
    monkeypatch.setattr(admin_service, "ADMIN_DEFAULT_EMAIL", "chsubhashlabworks@gmail.com")
    monkeypatch.setattr(admin_service, "ADMIN_DEFAULT_PASSWORD", "testpass123")
    monkeypatch.setattr(admin_routes, "SYNC_LOCK_PATH", tmp_path / "sync.lock")
    with admin_routes._sync_state_lock:
        admin_routes._sync_state["in_progress"] = False
        admin_routes._sync_state["last_error"] = None
        admin_routes._sync_state["last_source"] = None

    flask_app = app_module.create_app()
    flask_app.config["TESTING"] = True
    return flask_app.test_client()


def test_admin_auth_guards(admin_client):
    # Unauthenticated /admin redirects to /admin/login
    resp = admin_client.get("/admin/dashboard")
    assert resp.status_code == 302
    assert "/admin/login" in resp.headers["Location"]

    # Unauthenticated API returns 401
    api_resp = admin_client.get("/admin/api/status")
    assert api_resp.status_code == 401


def test_admin_login_logout_and_sqlite_persistence(admin_client):
    # Bad password rejected
    bad = admin_client.post("/admin/login", data={"username": "admin", "password": "wrong"})
    assert bad.status_code == 401

    # Valid login with admin email succeeds
    ok = admin_client.post(
        "/admin/login",
        data={"username": "chsubhashlabworks@gmail.com", "password": "testpass123"},
    )
    assert ok.status_code == 302
    assert "/admin/dashboard" in ok.headers["Location"]

    dash = admin_client.get("/admin/dashboard")
    assert dash.status_code == 200
    assert b"Manual Data Synchronization" in dash.data
    assert b"chsubhashlabworks@gmail.com" in dash.data

    # Create a second admin stored in SQLite
    created = admin_client.post(
        "/admin/api/admins",
        json={
            "username": "ops_admin",
            "email": "ops@vkr.test",
            "password": "opspassword1",
            "full_name": "Ops User",
        },
    )
    assert created.status_code == 201
    assert created.get_json()["admin"]["username"] == "ops_admin"
    assert created.get_json()["admin"]["email"] == "ops@vkr.test"

    # Change current admin password
    pw_res = admin_client.post(
        "/admin/api/change-password",
        json={"current_password": "testpass123", "new_password": "newpass456"},
    )
    assert pw_res.status_code == 200

    # Logout and verify new password works
    admin_client.post("/admin/logout")
    assert admin_client.get("/admin/dashboard").status_code == 302

    relogin = admin_client.post("/admin/login", data={"username": "admin", "password": "newpass456"})
    assert relogin.status_code == 302


def test_admin_manual_refresh_and_verification_audit(admin_client, monkeypatch):
    admin_client.post("/admin/login", data={"username": "admin", "password": "testpass123"})

    fake_report = {
        "sync_id": "20261129_100000",
        "started_at": "2026-11-29 10:00:00 UTC",
        "completed_at": "2026-11-29 10:00:02 UTC",
        "duration_seconds": 2.0,
        "overall_status": "Updated",
        "sources": {
            "amfi_nav_daily": {
                "status": "Updated",
                "inserted": 1245,
                "latest_observation_date": "2026-11-28",
            },
            "scheme_metadata": {"status": "Updated", "updated_schemes": 50},
            "indian_indices": {"status": "Updated", "validated_indices": 10},
        },
    }
    monkeypatch.setattr(admin_routes, "run_sync", lambda source="all", validate_only=False, dry_run=False: fake_report)

    trig = admin_client.post("/admin/api/refresh", json={"source": "all"})
    assert trig.status_code == 202
    assert trig.get_json()["status"] == "started"

    # Wait briefly for background worker thread to finish
    status_data = {}
    for _ in range(30):
        st = admin_client.get("/admin/api/status")
        assert st.status_code == 200
        status_data = st.get_json()
        if not status_data["in_progress"] and status_data["sync_history"]:
            break
        time.sleep(0.05)

    assert not status_data["in_progress"]
    assert len(status_data["sync_history"]) == 1
    entry = status_data["sync_history"][0]
    assert entry["triggered_by"] == "admin"
    assert entry["overall_status"] == "Updated"
    assert entry["amfi_inserted"] == 1245
    assert entry["amfi_latest_date"] == "2026-11-28"

