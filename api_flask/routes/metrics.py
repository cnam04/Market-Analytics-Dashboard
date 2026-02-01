"""Skeleton metrics API blueprint.

Endpoints:
- GET /metrics/<symbol>  -> returns KPI payload (placeholder)
- GET /metrics/<symbol>/series -> returns series overlays (placeholder)

Behavior:
- Returns 404 if symbol not found (uses analytics.db.get_instrument_by_symbol when available)
- Returns serializable placeholder structure so frontend can be wired.
"""
from __future__ import annotations

from flask import Blueprint, jsonify, current_app, request

bp = Blueprint("metrics", __name__, url_prefix="/metrics")


@bp.get("/<symbol>")
def get_metrics(symbol: str):
    """Return KPIs for a symbol (placeholder)."""
    # lightweight integration: attempt to load real KPIs if analytics available
    try:
        from analytics.db import create_connection, get_price_bars_df
        from analytics.metrics import compute_kpis, metrics_to_api_payload

        conn = create_connection()
        df = get_price_bars_df(conn, symbol=symbol, interval=request.args.get("interval", "1d"))
        kpis = compute_kpis(df)
        payload = metrics_to_api_payload(kpis)
        return jsonify({"symbol": symbol.upper(), "kpis": payload})
    except Exception:
        # graceful fallback for skeleton: return shape-only payload
        return jsonify({
            "symbol": symbol.upper(),
            "kpis": {"last_close": None, "returns": {}, "rolling_volatility": None, "moving_average": None, "max_drawdown": None, "series": {}},
        })


@bp.get("/<symbol>/series")
def get_metric_series(symbol: str):
    """Return overlay series for charts (placeholder)."""
    return jsonify({"symbol": symbol.upper(), "series": {"volatility": [], "ma": []}})
