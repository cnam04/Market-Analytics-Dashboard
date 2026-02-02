# Market Analytics Dashboard — API Contract (Flask)

## TL;DR ✅
- Lightweight JSON API for the Streamlit dashboard (MVP: local dev only).
- Provide cleaned time-series and precomputed metrics (no raw yfinance responses).
- No auth for MVP — keep interfaces stable and well-documented.

---

## Base
- Base URL (local dev): `http://127.0.0.1:5000`
- All endpoints return `application/json`
- Dates: ISO `YYYY-MM-DD` (date-only unless otherwise noted)
- Symbols: curated list (e.g., `USO`, `UNG`, `XLE`, `SPY`, `CL=F`)
- Default interval: `1d` (extend later)

---

## Standard response shapes

Success:

```json
{
  "success": true,
  "data": { /* object or array */ },
  "meta": { "as_of": "2026-01-31T12:00:00Z", "source": "yfinance", "cached": true }
}
```

Error:

```json
{
  "success": false,
  "error": { "code": "INVALID_SYMBOL", "message": "Symbol not supported", "details": [] }
}
```

HTTP codes: 200 (OK), 400 (Bad Request), 404 (Not Found), 500 (Server Error).

---

## Endpoints (MVP)

### GET /health
- Purpose: quick heartbeat and component status check
- Response: `{ "status": "ok" | "degraded", "checks": { "db": { "ok": true/false, ... } } }`

### GET /symbols
- Purpose: list all available instrument symbols for dropdown/selection
- Response example:
  ```json
  {
    "symbols": [
      { "symbol": "USO", "name": "Oil ETF", "asset_class": "Commodity", "currency": "USD" },
      { "symbol": "UNG", "name": "Natural Gas ETF", "asset_class": "Commodity", "currency": "USD" },
      { "symbol": "XLE", "name": "Energy Select Sector", "asset_class": "Equity", "currency": "USD" }
    ]
  }
  ```

### GET /timeseries/<symbol>
- Purpose: cleaned OHLCV for charting
- Query params: `interval` (default `1d`), `start`, `end`, `limit`
- Response:
  ```json
  {
    "symbol": "SPY",
    "interval": "1d",
    "rows": [
      { "bar_date": "2025-01-30", "open": 410.0, "high": 412.5, "low": 409.8, "close": 411.2, "adj_close": 411.2, "volume": 50000000 }
    ],
    "meta": { "cached": true, "last_refreshed": "2025-01-31T12:00:00Z" }
  }
  ```
- Returns 404 if symbol not found; 200 with empty array if no data in range

### GET /metrics/<symbol>
- Purpose: KPI snapshot + metric series for overlays
- Query params: `interval` (default `1d`), `vol_window` (default `20`), `ma_window` (default `20`), `limit`
- Response:
  ```json
  {
    "symbol": "SPY",
    "interval": "1d",
    "kpis": {
      "last_close": 411.2,
      "returns": { "1d": 0.0015, "5d": 0.012, "21d": 0.05 },
      "rolling_volatility": 0.15,
      "moving_average": 410.5,
      "max_drawdown": -0.08,
      "series": {
        "volatility": [["2025-01-30", 0.15], ["2025-01-31", 0.145]],
        "ma": [["2025-01-30", 410.5], ["2025-01-31", 410.6]]
      }
    },
    "rows_used": 252,
    "meta": { "cached": true, "last_refreshed": "2025-01-31T12:00:00Z" }
  }
  ```
- Returns 404 if symbol not found; 400 if insufficient data to compute metrics

### POST /refresh
- Purpose: trigger fetch → clean → persist for a symbol
- Request body (JSON):
  ```json
  { "symbol": "SPY", "interval": "1d", "dry_run": false }
  ```
- Response (success, 200):
  ```json
  {
    "symbol": "SPY",
    "interval": "1d",
    "dry_run": false,
    "result": { "rows_inserted": 10, "rows_updated": 2, "status": "SUCCESS" }
  }
  ```
- Returns 400 if symbol is missing; 500 on refresh failure

---

## (Optional) Endpoint: GET /correlation
- Compare two symbols over a period. Returns correlation float and overlap days; optional rolling series.

---

## Input validation rules (summary)
- `symbol` must be in supported list
- `start` <= `end` and must parse as ISO date
- `window` integer (recommended 5–252)
- `limit` integer with an upper cap (e.g., 20_000)

---

## Developer notes / best practices 🔧
- Always include `meta.as_of`, `meta.source` and `meta.cached` for reproducibility.
- Keep payloads small for UI (trim long historic arrays or provide pagination).

---
