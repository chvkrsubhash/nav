"""Module 09: About, Methodology, Data Status & Disclaimer."""

from __future__ import annotations

from flask import Blueprint, render_template

from config import APP_VERSION, RISK_FREE_RATE_ANNUAL
from database.schema import load_dataset_metadata
from services.sync_service import get_data_freshness_status

about_bp = Blueprint("about", __name__)


@about_bp.route("/about")
def index():
    meta = load_dataset_metadata()
    freshness = get_data_freshness_status()
    return render_template(
        "about.html",
        active_page="about",
        meta=meta,
        freshness=freshness,
        app_version=APP_VERSION,
        risk_free_rate_pct=RISK_FREE_RATE_ANNUAL * 100.0,
    )
