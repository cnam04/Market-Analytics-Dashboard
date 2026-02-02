"""Metrics API blueprint for Market Analytics Dashboard.

Endpoints:
- GET /metrics/<symbol>  -> returns KPI payload (last_close, returns, volatility, max_drawdown, MA)
- GET /metrics/<symbol>/series -> returns time-series data for chart overlays

Behavior:
- Returns 404 if symbol not found in the database.
- Returns 400 if insufficient price data to compute metrics.
- Supports query params: interval (default 1d), vol_window (default 20), ma_window (default 20).
"""
from __future__ import annotations

from flask import Blueprint, jsonify, request, abort
from werkzeug.exceptions import HTTPException

bp = Blueprint("metrics", __name__, url_prefix="/metrics")


@bp.get("/<symbol>", strict_slashes=False)
def get_metrics(symbol: str):
    """Return KPIs for a symbol.
    
    Query params:
      - interval: data interval (default: 1d)
      - vol_window: rolling volatility window in days (default: 20)
      - ma_window: moving average window in days (default: 20)
      - limit: max price bars to fetch (default: None, all available)
    
    Returns 404 if symbol not found.
    Returns 400 if insufficient price data to compute metrics.
    """
    try:
        from analytics.db import create_connection, get_instrument_by_symbol, get_price_bars_df, get_last_refreshed
        from analytics.metrics import compute_kpis, metrics_to_api_payload

        symbol_upper = symbol.upper()
        interval = request.args.get("interval", "1d")
        vol_window = int(request.args.get("vol_window", 20))
        ma_window = int(request.args.get("ma_window", 20))
        limit = request.args.get("limit")
        if limit:
            limit = int(limit)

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
            limit=limit,
        )

        # Require minimum data to compute metrics
        if len(df) < max(vol_window, ma_window):
            abort(400, f"insufficient price data: {len(df)} rows, need at least {max(vol_window, ma_window)}")

        # Compute KPIs
        kpis = compute_kpis(
            df,
            vol_window=vol_window,
            ma_window=ma_window,
            series_windows=("vol", "ma"),  # always include series for chart overlays
        )
        payload = metrics_to_api_payload(kpis)
        last_refreshed = get_last_refreshed(conn, inst["id"], interval)
        meta = {
            "cached": bool(last_refreshed),
            "last_refreshed": last_refreshed,
        }

        return jsonify({
            "symbol": symbol_upper,
            "interval": interval,
            "kpis": payload,
            "rows_used": len(df),
            "meta": meta,
        })

    except HTTPException:
        raise  # re-raise HTTP errors so they return the intended status code
    except ValueError as ve:
        abort(400, str(ve))
    except Exception as exc:
        abort(500, f"internal error: {str(exc)}")


@bp.get("/<symbol>/series", strict_slashes=False)
def get_metric_series(symbol: str):
    """Return time-series overlay data for charts.
    
    Query params:
      - interval: data interval (default: 1d)
      - vol_window: rolling volatility window in days (default: 20)
      - ma_window: moving average window in days (default: 20)
    
    Returns the same `series` object from compute_kpis() (volatility and MA as date/value pairs).
    """
    try:
        from analytics.db import create_connection, get_instrument_by_symbol, get_price_bars_df, get_last_refreshed
        from analytics.metrics import compute_kpis

        symbol_upper = symbol.upper()
        interval = request.args.get("interval", "1d")
        vol_window = int(request.args.get("vol_window", 20))
        ma_window = int(request.args.get("ma_window", 20))

        conn = create_connection()
        
        inst = get_instrument_by_symbol(conn, symbol_upper)
        if not inst:
            abort(404, f"symbol {symbol_upper} not found")

        df = get_price_bars_df(conn, symbol=symbol_upper, interval=interval)

        if len(df) < max(vol_window, ma_window):
            abort(400, f"insufficient price data for series: {len(df)} rows")

        kpis = compute_kpis(df, vol_window=vol_window, ma_window=ma_window, series_windows=("vol", "ma"))
        series = kpis.get("series", {})
        last_refreshed = get_last_refreshed(conn, inst["id"], interval)
        meta = {
            "cached": bool(last_refreshed),
            "last_refreshed": last_refreshed,
        }

        return jsonify({
            "symbol": symbol_upper,
            "interval": interval,
            "series": series,
            "meta": meta,
        })

    except HTTPException:
        raise  # re-raise HTTP errors so they return the intended status code
    except ValueError as ve:
        abort(400, str(ve))
    except Exception as exc:
        abort(500, f"internal error: {str(exc)}")
