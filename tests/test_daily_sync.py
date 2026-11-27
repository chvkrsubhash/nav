"""Automated tests for Daily Synchronization, Lock, AMFI Parser, Freshness Dashboard & Reports."""

import pytest
from app import app
from config import SYNC_LOCK_PATH
from scripts.daily_sync import run_sync
from scripts.sync_amfi_nav import parse_amfi_navall
from services.data_source_service import load_data_sources
from services.sync_service import acquire_sync_lock, get_data_freshness_status


def test_parse_amfi_navall_consolidated_format():
    sample = "\n".join([
        "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date",
        "Open Ended Schemes(Equity Scheme - Large Cap Fund)",
        "HDFC Mutual Fund",
        "101314;INF179K01BE2;-;HDFC Top 100 Fund;Direct Plan;Growth Option;1125.4500;26-Nov-2026",
        "101315;INF179K01BF9;-;HDFC Top 100 Fund;Regular Plan;IDCW Option;N.A.;26-Nov-2026",
    ])
    rows = parse_amfi_navall(sample)
    assert len(rows) == 1
    code, dt, nav, name, isin, amc, cat, src = rows[0]
    assert code == 101314
    assert dt == "2026-11-26"
    assert nav == pytest.approx(1125.45)
    assert "Direct Plan" in name
    assert isin == "INF179K01BE2"
    assert amc == "HDFC Mutual Fund"
    assert "Equity Scheme" in cat


def test_sync_lock_prevents_overlap():
    assert not SYNC_LOCK_PATH.exists()
    with acquire_sync_lock():
        assert SYNC_LOCK_PATH.exists()
        with pytest.raises(RuntimeError):
            with acquire_sync_lock():
                pass
    assert not SYNC_LOCK_PATH.exists()


def test_data_source_registry_and_about_freshness_dashboard():
    reg = load_data_sources()
    assert reg["schedule"]["time"] == "23:30"
    assert reg["schedule"]["timezone"] == "Asia/Kolkata"
    assert reg["sources"]["amfi_nav_daily"]["enabled"] is True
    assert reg["sources"]["indian_indices"]["enabled"] is False  # manual / disabled unless authorized

    freshness = get_data_freshness_status()
    assert freshness["validated_indices_count"] == 18

    resp = app.test_client().get("/about")
    assert resp.status_code == 200
    html = resp.data.decode("utf-8")
    assert "Data Status &amp; Synchronization Freshness" in html
    assert "NAV Research attempts to update its datasets daily" in html


def test_daily_sync_validate_only():
    rep = run_sync(validate_only=True)
    assert rep["overall_status"] == "Updated"
    assert rep["sources"]["validation"]["nav_exists"] is True

