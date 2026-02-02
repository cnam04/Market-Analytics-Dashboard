"""Timeseries API blueprint for Market Analytics Dashboard.

Endpoints:
- GET /timeseries/<symbol> -> returns OHLCV rows (JSON list)

Query params (optional):
  - interval: data interval (default: 1d)
  - start: ISO date (inclusive)
  - end: ISO date (inclusive)
  - limit: max rows to return
"""
from __future__ import annotations

from flask import Blueprint, jsonify, request, abort
from werkzeug.exceptions import HTTPException

bp = Blueprint("timeseries", __name__, url_prefix="/timeseries")


@bp.get("/<symbol>", strict_slashes=False)
def get_timeseries(symbol: str):
    """Return price bars for a symbol.
    
    Query params:
      - interval: data interval (default: 1d)
      - start: start date (ISO format, optional)
      - end: end date (ISO format, optional)
      - limit: max rows to return (optional)
    
    Returns 404 if symbol not found.
    Returns 200 with empty list if symbol exists but no data in date range.
    """
    try:
        from analytics.db import create_connection, get_instrument_by_symbol, get_price_bars_df, get_last_refreshed

        symbol_upper = symbol.upper()
        interval = request.args.get("interval", "1d")

        conn = create_connection()
        
        # Check if symbol exists
        inst = get_instrument_by_symbol(conn, symbol_upper)
        if not inst:
            abort(404, f"symbol {symbol_upper} not found")

        # Fetch price bars
        df = get_price_bars_df(
            conn,
            symbol=symbol_upper,
            interval=interval,
            start=request.args.get("start"),
            end=request.args.get("end"),
            limit=request.args.get("limit"),
        )

        last_refreshed = get_last_refreshed(conn, inst["id"], interval)
        meta = {
            "cached": bool(last_refreshed),
            "last_refreshed": last_refreshed,
        }

        # Lightweight serialization
        records = [
            {
                "bar_date": r["bar_date"].isoformat() if r.get("bar_date") is not None else None,
                "open": r.get("open"),
                "high": r.get("high"),
                "low": r.get("low"),
                "close": r.get("close"),
                "adj_close": r.get("adj_close"),
                "volume": r.get("volume"),
            }
            for r in df.to_dict(orient="records")
        ]
        return jsonify({"symbol": symbol_upper, "interval": interval, "rows": records, "meta": meta})

    except HTTPException:
        raise  # re-raise HTTP errors
    except Exception as exc:
        abort(500, f"internal error: {str(exc)}")
