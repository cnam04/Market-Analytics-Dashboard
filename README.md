# Market Analytics Dashboard

## Overview

A local-first analytics dashboard for commodity and equity market data. The system fetches OHLCV data from yfinance, persists cleaned bars to SQLite, and exposes metrics through a Flask REST API consumed by an interactive Streamlit UI.

## Features

- Data ingestion from yfinance for curated symbols (oil, natural gas, energy ETFs, index futures)
- SQLite persistence with upsert handling to avoid duplicates
- Flask REST API serving cleaned timeseries, computed metrics, and health status
- Streamlit dashboard with symbol selection, KPI cards, candlestick price charts, and data tables
- Response caching with metadata indicators (last refreshed timestamp)

## Architecture

**Data Pipeline:**  
yfinance -> Pandas cleaning/normalization -> SQLite (price_bars, instruments tables)

**API Layer:**  
Flask endpoints (`/health`, `/symbols`, `/timeseries/<symbol>`, `/metrics/<symbol>`, `/refresh`) validate inputs, orchestrate data ingestion, and return JSON responses with caching metadata.

**UI Layer:**  
Streamlit dashboard queries the Flask API to display KPIs (returns, volatility, max drawdown), interactive candlestick charts with zoom disabled on the y-axis, and tabular data views per selected symbol.

## Setup

**Requirements:**
- Python 3.9+
- Virtual environment recommended

**Installation:**
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Run Locally

**Start the Flask API:**
```bash
flask --app api_flask.app run --debug
```
API runs at `http://127.0.0.1:5000`

**Start the Streamlit UI:**
```bash
streamlit run app_streamlit/app.py
```
UI opens in browser (typically `http://localhost:8501`)

**Expected Endpoints:**
- `GET /health` - API health check and component status
- `GET /symbols` - List available instruments
- `GET /timeseries/<symbol>?interval=1d&start=YYYY-MM-DD&end=YYYY-MM-DD` - OHLCV data
- `GET /metrics/<symbol>?interval=1d` - Computed KPIs and rolling metrics
- `POST /refresh` - Trigger data refresh for specified symbol

## Configuration

**Environment Variables:**
- `API_BASE_URL` - Base URL for Flask API (default: `http://127.0.0.1:5000`)
- `DATABASE_PATH` - SQLite database file location (default: `data/market.db`)

**Defaults:**
- Interval: `1d` (daily bars)
- Cache TTL: 30-60 seconds depending on endpoint

## Next Steps
- Connect volatility window slider to metrics computation
- Connect moving average window slider to metrics computation
- Add CSV export for filtered timeseries data
- Implement symbol comparison and rolling correlation views
- Add preset watchlists for quick symbol group selection
- Create Docker Compose setup for single-command launch
