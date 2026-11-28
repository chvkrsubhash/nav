"""Report Page: Fund not found, Calculation errors, New feature / Bug reports."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from flask import Blueprint, jsonify, render_template, request

from config import DATA_DIR
from database.schema import load_dataset_metadata

report_bp = Blueprint("report", __name__)

REPORT_TYPES = (
    "Fund not found",
    "Calculation are wrong",
    "New feature / Bug from website",
)


@report_bp.route("/report")
def index():
    meta = load_dataset_metadata()
    pre_type = request.args.get("type", "Fund not found")
    if pre_type not in REPORT_TYPES:
        pre_type = REPORT_TYPES[0]
    pre_query = request.args.get("q", "")
    pre_page = request.args.get("page", "")
    return render_template(
        "report.html",
        active_page="report",
        meta=meta,
        report_types=REPORT_TYPES,
        pre_type=pre_type,
        pre_query=pre_query,
        pre_page=pre_page,
    )


@report_bp.route("/api/report", methods=["POST"])
def api_submit_report():
    payload = request.get_json(silent=True) or {}
    report_type = str(payload.get("report_type") or "").strip()
    if report_type not in REPORT_TYPES:
        return jsonify({"error": "Select a valid report category."}), 400

    details = str(payload.get("details") or "").strip()
    if len(details) < 3:
        return jsonify({"error": "Please enter brief details before submitting."}), 400

    record = {
        "report_id": f"VKR-{uuid.uuid4().hex[:8].upper()}",
        "submitted_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "report_type": report_type,
        "page": str(payload.get("page") or "")[:100],
        "fund_query": str(payload.get("fund_query") or "")[:200],
        "details": details[:2000],
    }

    reports_dir = DATA_DIR / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    with open(reports_dir / "user_reports.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    return jsonify({"status": "ok", "report_id": record["report_id"]})

