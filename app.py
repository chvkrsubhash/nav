"""Main Flask application entry point for the Mutual Fund Analytics & Research Platform."""

from __future__ import annotations

from flask import Flask, Response, jsonify, render_template, request

from config import APP_VERSION, DEBUG_MODE, SECRET_KEY
from reports.pdf_generator import build_analytics_pdf
from routes.about import about_bp
from routes.admin import admin_bp
from routes.calculators import calculators_bp
from routes.comparison import comparison_bp
from routes.correlation import correlation_bp
from routes.formula_library import formula_library_bp
from routes.heatmap import heatmap_bp
from routes.individual import individual_bp
from routes.market import market_bp
from routes.market_cycles import market_cycles_bp
from routes.monte_carlo import monte_carlo_bp
from routes.monthly_seasonality import monthly_seasonality_bp
from routes.peer import peer_bp
from routes.report import report_bp
from routes.screener import screener_bp
from routes.sip_analysis import sip_analysis_bp
from services.admin_service import init_admin_db


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = SECRET_KEY
    init_admin_db()

    # Register all module blueprints
    app.register_blueprint(comparison_bp)
    app.register_blueprint(peer_bp)
    app.register_blueprint(heatmap_bp)
    app.register_blueprint(individual_bp)
    app.register_blueprint(screener_bp)
    app.register_blueprint(market_bp)
    app.register_blueprint(market_cycles_bp)
    app.register_blueprint(sip_analysis_bp)
    app.register_blueprint(correlation_bp)
    app.register_blueprint(monthly_seasonality_bp)
    app.register_blueprint(monte_carlo_bp)
    app.register_blueprint(calculators_bp)
    app.register_blueprint(formula_library_bp)
    app.register_blueprint(about_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(admin_bp)

    @app.after_request
    def set_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.context_processor
    def inject_globals():
        return {"app_version": APP_VERSION}

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("about.html", active_page="about", meta={}, app_version=APP_VERSION, risk_free_rate_pct=6.0), 404

    @app.route("/api/export/page-pdf", methods=["POST"])
    def api_export_page_pdf():
        payload = request.get_json(silent=True) or {}
        title = str(payload.get("title") or "Research Report")[:100]
        subtitle = str(payload.get("subtitle") or "VKR Analysis — Data. Research. Clarity.")[:200]
        params = [(str(p[0])[:60], str(p[1])[:160]) for p in (payload.get("parameters") or []) if len(p) >= 2]
        kpis = [(str(k[0])[:60], str(k[1])[:120]) for k in (payload.get("kpis") or []) if len(k) >= 2]
        info_items = [(str(i[0])[:80], str(i[1])[:400]) for i in (payload.get("info_items") or []) if len(i) >= 2]
        charts = [(str(c[0])[:100], str(c[1])) for c in (payload.get("charts") or []) if len(c) >= 2][:10]
        headers = [str(h)[:40] for h in (payload.get("headers") or [])[:12]]
        rows = [[str(c)[:50] for c in r[:12]] for r in (payload.get("rows") or [])[:100]]
        tables = [
            {
                "title": str(t.get("title", ""))[:100],
                "headers": [str(h)[:40] for h in (t.get("headers") or [])[:12]],
                "rows": [[str(c)[:50] for c in r[:12]] for r in (t.get("rows") or [])[:80]],
            }
            for t in (payload.get("tables") or [])[:6]
        ]
        notes = [str(n)[:350] for n in (payload.get("notes") or [])[:5]]
        pri_warn = bool(payload.get("pri_warning", False))
        pdf_bytes = build_analytics_pdf(
            title=title,
            subtitle=subtitle,
            parameters=params,
            summary_metrics=kpis,
            table_headers=headers,
            table_rows=rows,
            notes=notes,
            pri_warning=pri_warn,
            charts=charts,
            info_items=info_items,
            tables=tables,
        )
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={"Content-Disposition": "attachment; filename=vkr_analysis_report.pdf"},
        )

    return app


app = create_app()

if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=DEBUG_MODE)

