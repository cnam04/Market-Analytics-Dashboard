"""Skeleton timeseries API blueprint.

Endpoints:
- GET /timeseries/<symbol> -> returns OHLCV rows (JSON list)

Query params supported (optional): start, end, limit, interval
"""
from __future__ import annotations

from flask import Blueprint, jsonify, request

bp = Blueprint("timeseries", __name__, url_prefix="/timeseries")


@bp.get("/<symbol>")
def get_timeseries(symbol: str):
    """Return recent price bars for `symbol` (best-effort).

    Uses `analytics.db.get_price_bars_df` when available; otherwise returns
    an empty list with the canonical response shape so the UI can be wired.
    """
    try:
        from analytics.db import create_connection, get_price_bars_df

        conn = create_connection()
        df = get_price_bars_df(
            conn,
            symbol=symbol,
            interval=request.args.get("interval", "1d"),
            start=request.args.get("start"),
            end=request.args.get("end"),
            limit=request.args.get("limit"),
        )
        # lightweight serialization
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
        return jsonify({"symbol": symbol.upper(), "rows": records})
    except Exception:
        return jsonify({"symbol": symbol.upper(), "rows": []})
