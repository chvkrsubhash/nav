"""Automated tests for Formula Registry, 14-page navigation, and Global Disclaimer Banner."""

import importlib
from app import app
from routes.formula_library import load_formula_registry


def test_formula_registry_completeness_and_python_refs():
    reg = load_formula_registry()
    cat_ids = {c["id"] for c in reg["categories"]}
    assert cat_ids == {"A", "B", "C", "D", "E", "F", "G", "H", "I"}
    assert len(reg["formulas"]) >= 16

    for f in reg["formulas"]:
        for key in ("id", "name", "category", "latex", "plain_text", "purpose", "variables", "units", "example", "interpretation", "min_data", "assumptions", "limitations", "module", "module_url", "python_ref", "version"):
            assert f.get(key), f"Formula {f.get('id')} missing {key}"
        mod_path, fn_name = f["python_ref"].split("::")
        mod = importlib.import_module(mod_path.replace("/", ".").removesuffix(".py"))
        assert hasattr(mod, fn_name), f"Missing Python ref {f['python_ref']}"


def test_all_14_pages_and_disclaimer_banner():
    client = app.test_client()
    routes = [
        "/", "/peer", "/heatmap", "/individual", "/screener",
        "/market", "/market-cycles", "/sip-analysis", "/correlation",
        "/monthly-seasonality", "/monte-carlo", "/calculators",
        "/formula-library", "/about",
    ]
    assert len(routes) == 14
    for path in routes:
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"
        html = resp.data.decode("utf-8", errors="replace")
        assert "globalDisclaimerTicker" in html, f"{path} missing disclaimer ticker"
        assert "tickerPauseBtn" in html, f"{path} missing ticker pause button"
        assert "disclaimerModal" in html, f"{path} missing disclaimer modal"
        assert "Mutual fund investments are subject to market risks." in html

