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
- Purpose: quick heartbeat
- Response: `{ success: true, data: { status: "ok" }, meta: { as_of } }`

### GET /symbols
- Purpose: supported-symbols dropdown
- Response example:
  `{ "success": true, "data": { "supported_symbols": ["USO","UNG","XLE","SPY"] } }`

### POST /refresh
- Purpose: force-fetch → clean → persist
- Body (JSON): `{ "symbol": "SPY", "interval": "1d", "start": "2024-01-01", "end": "2025-01-01" }`
- Behaviour: sensible defaults if dates missing (e.g., last 2 years)
- Response (success):
  `{ "symbol": "SPY", "interval": "1d", "rows_inserted": 250, "rows_updated": 0, "fetched_range": {"start":"...","end":"..."}, "as_of": "..." }`

### GET /timeseries
- Purpose: cleaned OHLCV for charting
- Query params: `symbol` (required), `interval` (default `1d`), `start`, `end`, `limit`
- Response keys: `symbol`, `interval`, `start`, `end`, `rows: [{ date, open, high, low, close, adj_close?, volume? }]`, `meta` (source/last_refreshed/cached)

### GET /metrics
- Purpose: KPI snapshot + metric series for overlays
- Query params: `symbol` (required), `interval`, `window` (default `20`), `start`, `end`
- Response (abridged):
  `{ "symbol":"SPY", "window":20, "latest": { "last_close": 410.2, "return_1d": 0.005 }, "series": { "dates": [...], "close": [...], "ma": [...] }, "meta": { "as_of":"...", "computed_from_rows": 500 }}`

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
