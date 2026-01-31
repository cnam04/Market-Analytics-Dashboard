# System architecture — Market Analytics Dashboard

## Summary
Small, local-first analytics stack:
- Data: yfinance → cleaned (Pandas) → persisted (SQLite)
- API: Flask serves cleaned data + metrics
- UI: Streamlit consumes the Flask API

## Components & responsibilities 🔧
- `analytics/` — data ingestion, cleaning, metrics (pure Python)
- `data/` — SQLite DB file (MVP: single file)
- `api_flask/` — REST layer; validation, caching, orchestration
- `app_streamlit/` — interactive dashboard; purely client of the API

## Data flow (MVP)
1. Streamlit requests symbol list
2. User selects symbol / range
3. Streamlit → GET `/timeseries` and `/metrics`
4. If missing/stale, user triggers POST `/refresh` → API fetches from yfinance → cleans → upserts into SQLite → returns status

## Resilience & caching
- SQLite stores `fetched_at` per row and a `last_refreshed` per symbol+interval.
- API exposes `meta.cached` and `meta.last_refreshed` so UI can show trust indicators.
- MVP cache strategy: manual (Refresh button). Auto-refresh is a follow-up.

## Run & dev ergonomics (commands)
- Run API: `flask --app api_flask.app run --reload`
- Run UI: `streamlit run app_streamlit/app.py`
- Tests: `pytest -q`

## Non-goals (MVP) ⚠️
- Real-time streaming, multi-user auth, heavy infra (K8s), production-grade telemetry.

## Observability & error handling
- API: validate inputs → return consistent error shape
- Log exceptions to console; include `as_of` and `source` in responses for debugging
- Streamlit: show friendly messages and actionable suggestions (e.g., widen range, refresh)

