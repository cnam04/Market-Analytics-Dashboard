"""Skeleton refresh API blueprint.

Endpoints:
- POST /refresh  -> trigger a refresh for a symbol (developer-only; idempotent)

Request JSON:
  { "symbol": "AAPL", "interval": "1d", "dry_run": true }

Behavior:
- Calls into `analytics.refresh.refresh_symbol` when available.
- Returns a `refresh_log`-like summary (rows_inserted/updated) or a placeholder.
"""
from __future__ import annotations

from flask import Blueprint, jsonify, request, abort

bp = Blueprint("refresh", __name__, url_prefix="/refresh")


@bp.post("/")
def post_refresh():
    payload = request.get_json() or {}
    symbol = (payload.get("symbol") or payload.get("ticker"))
    if not symbol:
        abort(400, "missing symbol in request body")

    interval = payload.get("interval", "1d")
    dry_run = bool(payload.get("dry_run", False))

    try:
        from analytics.refresh import refresh_symbol

        result = refresh_symbol(symbol.upper(), interval=interval, dry_run=dry_run)
        # refresh_symbol returns a dict-like summary in the current codebase
        return jsonify({"symbol": symbol.upper(), "result": result})
    except Exception as exc:
        # for skeleton, return a plausible placeholder
        return jsonify({"symbol": symbol.upper(), "result": {"rows_inserted": 0, "rows_updated": 0, "status": "SKIPPED", "error": str(exc)}}), 202
