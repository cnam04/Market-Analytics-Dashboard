# Streamlit UI outline — Market Analytics Dashboard

## UI principles
- Single-page MVP: filters left, results right
- All data via Flask API (no direct yfinance calls in Streamlit)
- Fast feedback and clear action affordances (Refresh, presets)

---

## Page layout

Sidebar (controls)
- `Symbol` dropdown (GET `/symbols`)
- `Date range` (default: last 2 years)
- `Interval` (MVP: `1d`)
- `Rolling window` (default 20; options: 10,20,50,100,200)
- Toggles: MA overlay, show volatility
- Button: **Refresh data** (POST `/refresh`)
- Presets: e.g., "Energy proxies"

Main area
- Status line: selected symbol, `last_refreshed`, `cached` indicator
- KPI row (cards)
- Price chart (+ optional MA overlay)
- Secondary chart: returns or rolling vol
- Data table (paged, last 200 rows) + CSV download

---

## KPI cards (from GET `/metrics`)
- Last close
- 1d / 5d / 21d returns
- Rolling volatility (window)
- Max drawdown

---

## Charts
- Price time-series (primary) with optional MA overlay
- Secondary: returns or rolling volatility
- UX: hover tooltips, zoom, and clear legends

---

## Interaction & UX
- On controls change: fetch `/timeseries` and `/metrics` (debounce inputs)
- On **Refresh**: call POST `/refresh`, then re-fetch and clear cache for that symbol
- Show loading state and friendly error messages

---

## Error & empty states
- API unreachable → show prominent error + troubleshooting (check API, try Refresh)
- Empty result → suggest widening date range or clicking Refresh
- Validation prevented via dropdown controls where possible

---

## Performance
- Cache `/timeseries` and `/metrics` per `(symbol,start,end,window)`
- On refresh: invalidate cache for that symbol/interval

---

## Accessibility & polish (optional)
- Keyboard focus for sidebar controls
- Clear color contrast for KPI cards

---

