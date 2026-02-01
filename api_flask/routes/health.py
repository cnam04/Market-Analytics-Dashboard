"""Health-check blueprint for Market Analytics Dashboard.

Endpoints:
- GET /health -> returns overall service health and component checks

Behavior:
- Attempts a lightweight DB check via `analytics.db.create_connection()`.
- Supports optional `?symbol=` query parameter to include last_refreshed for that symbol.
- Always returns 200 with a `status` field; individual component checks report their own `ok` value
  (useful for orchestration systems that prefer a 200 with structured body during dev).
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from flask import Blueprint, jsonify, request

bp = Blueprint("health", __name__, url_prefix="/health")


# Accept both `/health` and `/health/` to avoid a 308 redirect during tests
@bp.get("", strict_slashes=False)
@bp.get("/", strict_slashes=False)
def health_check():
    """Return a small health-check report.

    Query params:
      - symbol: optional ticker to include `last_refreshed` for that instrument
    """
    symbol = request.args.get("symbol")

    checks: Dict[str, Any] = {}
    overall_ok = True

    # DB check (best-effort)
    try:
        from analytics.db import create_connection, get_instrument_by_symbol, get_price_bars_df

        conn = create_connection()
        # basic liveliness: list instruments (cheap)
        try:
            rows = []
            try:
                rows = [] if conn is None else []
                # use fetch_all_instruments if available (non-destructive)
                from analytics.db import fetch_all_instruments

                rows = fetch_all_instruments(conn)
            except Exception:
                # fallback: try a harmless query
                cur = conn.execute("SELECT 1")
                _ = cur.fetchone()

            checks["db"] = {"ok": True, "instruments_count": len(rows)}

            # symbol-specific info
            if symbol:
                inst = get_instrument_by_symbol(conn, symbol)
                if inst:
                    df = get_price_bars_df(conn, instrument_id=inst["id"], interval=request.args.get("interval", "1d"))
                    # last_refreshed: most recent fetched_at in price_bars (or null)
                    last = None
                    if not df.empty and "fetched_at" in df.columns:
                        vals = df["fetched_at"].dropna()
                        if not vals.empty:
                            last = str(vals.max())
                    checks["symbol"] = {"found": True, "symbol": symbol.upper(), "last_refreshed": last}
                else:
                    checks["symbol"] = {"found": False, "symbol": symbol.upper(), "last_refreshed": None}
        except Exception as exc:  # defensive: any DB sub-op failed
            checks["db"] = {"ok": False, "error": str(exc)}
            overall_ok = False
    except Exception as exc:  # analytics.db not importable or connection failed
        checks["db"] = {"ok": False, "error": str(exc)}
        overall_ok = False

    status = "ok" if overall_ok else "degraded"
    payload = {"status": status, "checks": checks}
    return jsonify(payload)
