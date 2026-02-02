"""Symbols/instruments API blueprint.

Endpoints:
- GET /symbols -> list all available instruments
"""
from __future__ import annotations

from flask import Blueprint, jsonify, abort
from werkzeug.exceptions import HTTPException

bp = Blueprint("symbols", __name__, url_prefix="/symbols")


@bp.get("", strict_slashes=False)
@bp.get("/", strict_slashes=False)
def list_symbols():
    """Return list of all available instrument symbols.
    
    Returns 200 with array of symbol objects: [{ symbol, name, asset_class, ... }]
    """
    try:
        from analytics.db import create_connection, fetch_all_instruments

        conn = create_connection()
        instruments = fetch_all_instruments(conn)
        
        # Extract minimal data for UI (symbol, name, asset_class)
        symbols = [
            {
                "symbol": inst["symbol"],
                "name": inst.get("name", inst["symbol"]),
                "asset_class": inst.get("asset_class", "unknown"),
                "currency": inst.get("currency", "USD"),
            }
            for inst in instruments
        ]
        return jsonify({"symbols": symbols})

    except HTTPException:
        raise
    except Exception as exc:
        abort(500, f"internal error: {str(exc)}")
