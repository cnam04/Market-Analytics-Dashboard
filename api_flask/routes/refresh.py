"""Refresh API blueprint for Market Analytics Dashboard.

Endpoints:
- POST /refresh  -> trigger a refresh for a symbol (idempotent)

Request JSON:
  { "symbol": "AAPL", "interval": "1d", "dry_run": false }

Behavior:
- Calls `analytics.refresh.refresh_symbol()` to fetch/transform/upsert price bars.
- Returns the refresh result (rows_inserted, rows_updated, status) or an error.
- dry_run=true shows what would be done without persisting.
"""
from __future__ import annotations

from flask import Blueprint, jsonify, request, abort
from werkzeug.exceptions import HTTPException

bp = Blueprint("refresh", __name__, url_prefix="/refresh")


@bp.post("/", strict_slashes=False)
def post_refresh():
    """Trigger a refresh for a symbol.
    
    Request JSON:
      - symbol: required, ticker symbol (e.g., "AAPL")
      - interval: optional, data interval (default: "1d")
      - dry_run: optional, if true, preview only (default: false)
    
    Returns 400 if symbol is missing.
    Returns 200 on success with result summary.
    Returns 500 on error.
    """
    payload = request.get_json() or {}
    symbol = (payload.get("symbol") or payload.get("ticker"))
    if not symbol:
        abort(400, "missing symbol in request body")

    interval = payload.get("interval", "1d")
    dry_run = bool(payload.get("dry_run", False))

    try:
        from analytics.refresh import refresh_symbol

        result = refresh_symbol(symbol.upper(), interval=interval, dry_run=dry_run)
        return jsonify({
            "symbol": symbol.upper(),
            "interval": interval,
            "dry_run": dry_run,
            "result": result,
        }), 200

    except HTTPException:
        raise  # re-raise HTTP errors
    except Exception as exc:
        abort(500, f"refresh failed: {str(exc)}")
