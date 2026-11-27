"""Main Flask application entry point for the Mutual Fund Analytics & Research Platform."""

from __future__ import annotations

from flask import Flask, render_template

from config import APP_VERSION, DEBUG_MODE, SECRET_KEY
from routes.about import about_bp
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
from routes.screener import screener_bp
from routes.sip_analysis import sip_analysis_bp


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = SECRET_KEY

    # Register all fourteen module blueprints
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

    return app


app = create_app()

if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=DEBUG_MODE)

