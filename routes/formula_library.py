"""Module 13 (Resources): Financial Formula Library."""

from __future__ import annotations

import json
from flask import Blueprint, jsonify, render_template

from config import CONFIG_DIR
from database.schema import load_dataset_metadata

formula_library_bp = Blueprint("formula_library", __name__)
REGISTRY_PATH = CONFIG_DIR / "formula_registry.json"


def load_formula_registry() -> dict:
    with open(REGISTRY_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


@formula_library_bp.route("/formula-library")
def index():
    meta = load_dataset_metadata()
    registry = load_formula_registry()
    return render_template(
        "formula_library.html",
        active_page="formula_library",
        meta=meta,
        registry=registry,
    )


@formula_library_bp.route("/api/formula-library")
def api_formula_library():
    return jsonify(load_formula_registry())

