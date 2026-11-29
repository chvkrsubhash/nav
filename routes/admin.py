"""Admin authentication, manual data refresh trigger, and download verification routes."""

from __future__ import annotations

import json
import threading
from functools import wraps
from typing import Any, Callable

from flask import (
    Blueprint,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from config import DATA_DIR, SYNC_LOCK_PATH
from database.schema import load_dataset_metadata
from scripts.daily_sync import run_sync
from services.admin_service import (
    authenticate_admin,
    change_admin_password,
    create_admin,
    get_admin_by_id,
    get_sync_audit_history,
    list_admins,
    record_sync_audit,
)
from services.sync_service import get_data_freshness_status

admin_bp = Blueprint("admin", __name__)

_ALLOWED_SOURCES = {"all", "amfi", "metadata", "indices", "validate"}
_sync_state_lock = threading.Lock()
_sync_state: dict[str, Any] = {
    "in_progress": False,
    "last_error": None,
    "last_source": None,
}


def admin_required(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Require an authenticated admin session."""

    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        admin = get_admin_by_id(session.get("admin_id"))
        if admin is None:
            session.pop("admin_id", None)
            session.pop("admin_username", None)
            if request.path.startswith("/admin/api/"):
                return jsonify({"error": "Admin authentication required."}), 401
            return redirect(url_for("admin.login"))
        g.current_admin = admin
        return fn(*args, **kwargs)

    return wrapper


def _load_recent_reports(limit: int = 20) -> list[dict[str, Any]]:
    fp = DATA_DIR / "reports" / "user_reports.jsonl"
    if not fp.exists():
        return []
    items: list[dict[str, Any]] = []
    with open(fp, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    items.reverse()
    return items[:limit]


def _run_sync_worker(source: str, triggered_by: str) -> None:
    try:
        validate_only = source == "validate"
        sync_source = "all" if validate_only else source
        report = run_sync(source=sync_source, validate_only=validate_only, dry_run=False)
        record_sync_audit(triggered_by=triggered_by, source_filter=source, report=report)
        with _sync_state_lock:
            _sync_state["last_error"] = report.get("error")
    except Exception as exc:
        err_report = {
            "overall_status": "Update failed",
            "error": str(exc),
            "sources": {},
        }
        try:
            record_sync_audit(triggered_by=triggered_by, source_filter=source, report=err_report)
        except Exception:
            pass
        with _sync_state_lock:
            _sync_state["last_error"] = str(exc)
    finally:
        with _sync_state_lock:
            _sync_state["in_progress"] = False


@admin_bp.route("/admin")
def index():
    if get_admin_by_id(session.get("admin_id")) is not None:
        return redirect(url_for("admin.dashboard"))
    return redirect(url_for("admin.login"))


@admin_bp.route("/admin/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if get_admin_by_id(session.get("admin_id")) is not None:
            return redirect(url_for("admin.dashboard"))
        meta = load_dataset_metadata()
        return render_template("admin_login.html", active_page="admin", meta=meta, error=None)

    if request.is_json:
        payload = request.get_json(silent=True) or {}
        username = str(payload.get("username") or "")
        password = str(payload.get("password") or "")
    else:
        username = str(request.form.get("username") or "")
        password = str(request.form.get("password") or "")

    admin = authenticate_admin(username, password)
    if admin is None:
        if request.is_json:
            return jsonify({"error": "Invalid username or password."}), 401
        meta = load_dataset_metadata()
        return render_template(
            "admin_login.html",
            active_page="admin",
            meta=meta,
            error="Invalid username or password.",
            username=username,
        ), 401

    session["admin_id"] = admin["id"]
    session["admin_username"] = admin["username"]
    if request.is_json:
        return jsonify({"status": "ok", "admin": admin})
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/admin/logout", methods=["GET", "POST"])
def logout():
    session.pop("admin_id", None)
    session.pop("admin_username", None)
    return redirect(url_for("admin.login"))


@admin_bp.route("/admin/dashboard")
@admin_required
def dashboard():
    meta = load_dataset_metadata()
    freshness = get_data_freshness_status()
    sync_history = get_sync_audit_history(20)
    admins = list_admins()
    user_reports = _load_recent_reports(20)
    return render_template(
        "admin_dashboard.html",
        active_page="admin",
        meta=meta,
        current_admin=g.current_admin,
        freshness=freshness,
        sync_history=sync_history,
        admins=admins,
        user_reports=user_reports,
        in_progress=bool(_sync_state["in_progress"] or SYNC_LOCK_PATH.exists()),
    )


@admin_bp.route("/admin/api/refresh", methods=["POST"])
@admin_required
def api_refresh():
    payload = request.get_json(silent=True) or {}
    source = str(payload.get("source") or "all").strip().lower()
    if source not in _ALLOWED_SOURCES:
        return jsonify({"error": f"Unsupported source '{source}'."}), 400

    with _sync_state_lock:
        if _sync_state["in_progress"] or SYNC_LOCK_PATH.exists():
            return jsonify({"error": "A data synchronization is already in progress."}), 409
        _sync_state["in_progress"] = True
        _sync_state["last_error"] = None
        _sync_state["last_source"] = source

    triggered_by = g.current_admin["username"]
    worker = threading.Thread(
        target=_run_sync_worker,
        args=(source, triggered_by),
        daemon=True,
        name=f"admin-sync-{source}",
    )
    worker.start()
    return jsonify({"status": "started", "source": source, "triggered_by": triggered_by}), 202


@admin_bp.route("/admin/api/status", methods=["GET"])
@admin_required
def api_status():
    with _sync_state_lock:
        in_progress = bool(_sync_state["in_progress"] or SYNC_LOCK_PATH.exists())
        last_error = _sync_state["last_error"]
        last_source = _sync_state["last_source"]

    return jsonify(
        {
            "in_progress": in_progress,
            "last_error": last_error,
            "last_source": last_source,
            "freshness": get_data_freshness_status(),
            "sync_history": get_sync_audit_history(20),
        }
    )


@admin_bp.route("/admin/api/change-password", methods=["POST"])
@admin_required
def api_change_password():
    payload = request.get_json(silent=True) or {}
    current_pw = str(payload.get("current_password") or "")
    new_pw = str(payload.get("new_password") or "")
    ok, msg = change_admin_password(g.current_admin["id"], current_pw, new_pw)
    if not ok:
        return jsonify({"error": msg}), 400
    return jsonify({"status": "ok", "message": msg})


@admin_bp.route("/admin/api/admins", methods=["POST"])
@admin_required
def api_create_admin():
    payload = request.get_json(silent=True) or {}
    try:
        created = create_admin(
            username=str(payload.get("username") or ""),
            password=str(payload.get("password") or ""),
            email=str(payload.get("email") or ""),
            full_name=str(payload.get("full_name") or ""),
            role=str(payload.get("role") or "admin"),
        )
        return jsonify({"status": "ok", "admin": created}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

