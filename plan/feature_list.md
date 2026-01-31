# Feature list — Market Analytics Dashboard

## Goal
Ship a demo-quality dashboard that exercises resume-level skills: data ingestion, cleaning, metric computation, persistence, API, and interactive UI.

---

## Priority roadmap (1 = highest)
1. Core ingestion + cleaning + persistence (SQLite)
2. Flask API endpoints required by Streamlit
3. Streamlit dashboard: filters, KPIs, charts
4. Tests for metric calculations
5. UX polish + basic caching

---

## MVP (must-have) ✅
- Data ingestion from yfinance for a curated symbol list
- Clean + normalize OHLCV (Pandas)
- Persist cleaned bars to SQLite with upsert
- Compute KPIs: 1d/5d/21d returns, rolling MA, rolling vol, max drawdown
- Flask endpoints: `/health`, `/symbols`, `/refresh`, `/timeseries`, `/metrics`
- Streamlit UI: sidebar filters, KPI cards, price chart + MA overlay, data table
- Minimal unit tests for metrics

## Stretch (nice-to-have) ✨
- Symbol comparison + rolling correlation
- Presets / watchlist
- CSV export for filtered data
- Dockerfile + docker-compose
- Cached metric snapshots in DB

## Non-goals (this sprint) ⚠️
- Real-time streaming or websockets
- Auth / multi-tenant features
- Full ML model development or infra (K8s)

---

## Testing & QA
- Unit tests: metrics for small datasets and missing-values handling (2–4 tests)
- End-to-end: Streamlit → Flask → DB (smoke test)

---

