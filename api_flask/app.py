"""Flask application factory and blueprint registration for Market Analytics Dashboard.

This module provides:
- create_app(...) -> Flask  : canonical factory (preferred for tests)
- `app` (optional)         : an application instance usable by `flask run`

Blueprint discovery / contract:
- Each endpoint should live in `api_flask/routes/<name>.py` and export one of:
    - `bp` : a Flask `Blueprint` instance, or
    - `create_blueprint()` : callable returning a Blueprint
- Example route module: `api_flask/routes/metrics.py` should expose `bp`.

Usage:
- In dev: `python -m api_flask.app` (starts development server)
- For WSGI/production: use `create_app()` from your server entrypoint

Design notes:
- Gracefully skips missing route modules (useful while developing endpoints)
- Provides JSON error handlers and simple logging
"""
from __future__ import annotations

import importlib
import logging
from typing import Iterable, Optional
from pathlib import Path

from flask import Flask, Blueprint, jsonify, request

_logger = logging.getLogger(__name__)


def _register_blueprint_if_available(app: Flask, module_name: str) -> None:
    """Attempt to import `api_flask.routes.{module_name}` and register its blueprint.

    The module is expected to expose either `bp` (Blueprint) or
    `create_blueprint()` (callable returning a Blueprint).
    Missing modules are skipped (logged at DEBUG).
    """
    fullname = f"api_flask.routes.{module_name}"
    try:
        mod = importlib.import_module(fullname)
    except Exception as exc:  # import-time errors should not kill the app
        _logger.debug("route module not available: %s — %s", fullname, exc)
        return

    bp: Optional[Blueprint] = None
    if hasattr(mod, "bp") and isinstance(getattr(mod, "bp"), Blueprint):
        bp = getattr(mod, "bp")
    elif hasattr(mod, "create_blueprint") and callable(getattr(mod, "create_blueprint")):
        try:
            bp = getattr(mod, "create_blueprint")()
        except Exception as exc:
            _logger.exception("create_blueprint() in %s raised — skipping: %s", fullname, exc)
            return

    if bp is None:
        _logger.debug("module %s found but no `bp` or `create_blueprint()` present — skipping", fullname)
        return

    app.register_blueprint(bp)
    _logger.info("registered blueprint: %s -> %s", bp.name, getattr(bp, "url_prefix", None))


def create_app(register: Optional[Iterable[str]] = None, *, testing: bool = False) -> Flask:
    """Application factory.

    Args:
        register: iterable of route module basenames to register from `api_flask.routes`.
                  If None, a sensible default set is used.
        testing: enables testing mode on the Flask app (useful for pytest)
    """
    # Provide an explicit root_path (resolves issues when import metadata is missing
    # or when running under import hooks). This makes create_app robust for tests
    # and for alternative import mechanisms.
    root = Path(__file__).resolve().parent
    app = Flask(__name__, root_path=str(root))
    app.config.from_mapping(TESTING=bool(testing))

    # logging: keep it quiet by default but visible in dev
    if app.debug or app.config["TESTING"]:
        logging.basicConfig(level=logging.INFO)

    # default set of route modules to attempt to register
    default_routes = ("health", "symbols", "metrics", "timeseries", "refresh")
    for name in (tuple(register) if register is not None else default_routes):
        _register_blueprint_if_available(app, name)

    # small JSON error handlers so clients always get JSON
    @app.errorhandler(404)
    def _not_found(err):
        return jsonify({"error": "not_found", "message": str(err)}), 404

    @app.errorhandler(500)
    def _server_error(err):
        _logger.exception("internal server error: %s", err)
        return jsonify({"error": "server_error", "message": "internal server error"}), 500

    @app.before_request
    def _log_request():
        _logger.debug("%s %s", request.method, request.path)

    # lightweight health-check convenience endpoint (in addition to blueprint)
    @app.route("/", methods=["GET"])
    def _root():
        return jsonify({"status": "ok", "app": "Market Analytics Dashboard"})

    return app


# provide a module-level app for `flask run` and simple dev use
app = create_app()


if __name__ == "__main__":
    # quick dev runner: respect FLASK_RUN_PORT / FLASK_RUN_HOST if set
    import os

    port = int(os.environ.get("FLASK_RUN_PORT", 5000))
    host = os.environ.get("FLASK_RUN_HOST", "127.0.0.1")
    _logger.info("starting dev server on %s:%s", host, port)
    app.run(host=host, port=port, debug=True)
