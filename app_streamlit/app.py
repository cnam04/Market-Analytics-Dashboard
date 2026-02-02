"""Market Analytics Dashboard - Streamlit UI.

Simple dashboard to view market metrics, timeseries, and health status.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import Optional

import requests
import streamlit as st
import pandas as pd

# Configuration
API_BASE_URL = os.environ.get("API_BASE_URL", "http://127.0.0.1:5000")


@st.cache_data(ttl=30)
def fetch_health() -> dict:
    """Fetch health status from the API (cached for 30 seconds).
    
    Returns a dict with keys: status, checks (or empty dict on failure).
    """
    try:
        response = requests.get(f"{API_BASE_URL}/health", timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception as exc:
        return {"status": "error", "error": str(exc), "checks": {}}


@st.cache_data(ttl=60)
def fetch_symbols() -> list[dict]:
    """Fetch available symbols from the API (cached for 60 seconds)."""
    try:
        response = requests.get(f"{API_BASE_URL}/symbols", timeout=5)
        response.raise_for_status()
        data = response.json()
        return data.get("symbols", [])
    except Exception as exc:
        st.error(f"Failed to fetch symbols: {exc}")
        return []


@st.cache_data(ttl=30)
def fetch_timeseries(symbol: str, interval: str, start: Optional[str], end: Optional[str]) -> dict:
    """Fetch timeseries data from the API (cached for 30 seconds)."""
    try:
        params = {"interval": interval}
        if start:
            params["start"] = start
        if end:
            params["end"] = end
        
        response = requests.get(f"{API_BASE_URL}/timeseries/{symbol}", params=params, timeout=5)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            st.error(f"Symbol {symbol} not found")
        else:
            st.error(f"Failed to fetch timeseries: {e}")
        return {"rows": [], "meta": {}}
    except Exception as exc:
        st.error(f"Failed to fetch timeseries: {exc}")
        return {"rows": [], "meta": {}}


@st.cache_data(ttl=30)
def fetch_metrics(symbol: str, interval: str, vol_window: int, ma_window: int) -> dict:
    """Fetch metrics from the API (cached for 30 seconds)."""
    try:
        params = {
            "interval": interval,
            "vol_window": vol_window,
            "ma_window": ma_window,
        }
        response = requests.get(f"{API_BASE_URL}/metrics/{symbol}", params=params, timeout=5)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            st.error(f"Symbol {symbol} not found")
        elif e.response.status_code == 400:
            # Flask abort returns plain text; extract message if JSON, otherwise use status
            try:
                error_detail = e.response.json().get("error", str(e.response.text))
            except Exception:
                error_detail = e.response.text or "insufficient data"
            st.warning(f"Insufficient data: {error_detail}")
        else:
            st.error(f"Failed to fetch metrics: {e}")
        return {"kpis": {}, "meta": {}}
    except Exception as exc:
        st.error(f"Failed to fetch metrics: {exc}")
        return {"kpis": {}, "meta": {}}



def main():
    st.set_page_config(page_title="Market Analytics", layout="wide")
    st.title("Market Analytics Dashboard")

    # Ensure DB is seeded with instruments on startup
    try:
        from analytics.db import create_connection, fetch_all_instruments
        from analytics.instruments_seed import get_seed_rows

        conn = create_connection()
        existing = fetch_all_instruments(conn)
        existing_symbols = {i["symbol"] for i in existing}
        
        # Seed any missing instruments
        from analytics.db import upsert_instruments
        seed_rows = get_seed_rows()
        missing = [r for r in seed_rows if r["symbol"] not in existing_symbols]
        if missing:
            upsert_instruments(conn, missing)
    except Exception:
        pass  # non-blocking: if seeding fails, just continue

    # API Status (top of page)
    st.subheader("API Status")
    health = fetch_health()
    
    status = health.get("status", "unknown")
    if status == "ok":
        st.success(f"✓ API is {status}")
    elif status == "degraded":
        st.warning(f"⚠ API is {status}")
    else:
        st.error(f"✗ API error: {health.get('error', 'unknown error')}")

    # Show component checks if available
    checks = health.get("checks", {})
    if checks:
        with st.expander("Component Checks"):
            for component, details in checks.items():
                if isinstance(details, dict):
                    ok = details.get("ok", False)
                    status_icon = "✓" if ok else "✗"
                    st.write(f"{status_icon} **{component}**: {ok}")
                    if not ok and "error" in details:
                        st.caption(f"Error: {details['error']}")
                else:
                    st.write(f"- {component}: {details}")

    st.divider()

    # Refresh all data button (main page)
    col_refresh, col_spacer = st.columns([2, 8])
    with col_refresh:
        if st.button("🔄 Refresh All Data", help="Fetch latest price data for all symbols", use_container_width=True):
            symbols = fetch_symbols()
            if symbols:
                progress_bar = st.progress(0)
                status_container = st.empty()
                
                total_inserted = 0
                total_updated = 0
                failed = []
                
                for idx, sym_info in enumerate(symbols):
                    symbol = sym_info["symbol"]
                    status_container.info(f"Fetching {symbol}... ({idx+1}/{len(symbols)})")
                    
                    try:
                        resp = requests.post(
                            f"{API_BASE_URL}/refresh/",
                            json={"symbol": symbol, "interval": "1d", "dry_run": False},
                            timeout=30
                        )
                        if resp.status_code == 200:
                            result = resp.json().get("result", {})
                            total_inserted += result.get("rows_inserted", 0)
                            total_updated += result.get("rows_updated", 0)
                        else:
                            failed.append(f"{symbol} ({resp.status_code})")
                    except Exception as exc:
                        failed.append(f"{symbol} ({exc})")
                    
                    progress_bar.progress((idx + 1) / len(symbols))
                
                # Clear cache so fresh data is displayed
                st.cache_data.clear()
                
                status_container.empty()
                progress_bar.empty()
                
                st.success(f"✓ Refresh complete! Inserted: {total_inserted}, Updated: {total_updated}")
                if failed:
                    st.warning(f"Failed to fetch: {', '.join(failed)}")

    st.divider()

    # Sidebar Controls
    st.sidebar.header("Controls")
    
    # Symbol selection
    symbols = fetch_symbols()
    if not symbols:
        st.sidebar.warning("No symbols available")
        return
    
    symbol_options = {s["symbol"]: f"{s['symbol']} - {s.get('name', 'N/A')}" for s in symbols}
    selected_symbol = st.sidebar.selectbox("Symbol", options=list(symbol_options.keys()), format_func=lambda x: symbol_options[x])
    
    interval = "1d"  # Fixed to daily data
    
    st.sidebar.divider()

    col1, col2 = st.sidebar.columns(2)
    with col1:
        start_date = st.date_input("Start Date", value=datetime.now() - timedelta(days=252))
    with col2:
        end_date = st.date_input("End Date", value=datetime.now())
    
    # Window settings for metrics
    st.sidebar.subheader("Metrics Windows")
    vol_window = st.sidebar.slider("Volatility Window (days)", min_value=5, max_value=60, value=20, step=5)
    ma_window = st.sidebar.slider("MA Window (days)", min_value=5, max_value=60, value=20, step=5)
    
    # Toggle for components
    show_timeseries = st.sidebar.checkbox("Show Timeseries", value=True)
    show_metrics = st.sidebar.checkbox("Show Metrics", value=True)

    st.sidebar.divider()

    # Main content
    if selected_symbol:
        st.header(f"{selected_symbol} - {interval}")
        
        start_str = start_date.isoformat() if start_date else None
        end_str = end_date.isoformat() if end_date else None

        # Metrics Section
        if show_metrics:
            st.subheader("Metrics")
            metrics_data = fetch_metrics(selected_symbol, interval, vol_window, ma_window)
            
            if metrics_data.get("kpis"):
                kpis = metrics_data["kpis"]
                meta = metrics_data.get("meta", {})
                
                # Show cache status
                if meta.get("cached"):
                    st.caption(f"✓ Cached as of {meta.get('last_refreshed', 'unknown')}")
                else:
                    st.caption("No cached data")
                
                # KPI cards
                col1, col2, col3, col4, col5 = st.columns(5)
                with col1:
                    st.metric("Last Close", f"${kpis.get('last_close', 'N/A'):.2f}" if kpis.get('last_close') else "N/A")
                with col2:
                    returns_1d = kpis.get("returns", {}).get("1d")
                    st.metric("1D Return", f"{returns_1d*100:.2f}%" if returns_1d else "N/A")
                with col3:
                    returns_5d = kpis.get("returns", {}).get("5d")
                    st.metric("5D Return", f"{returns_5d*100:.2f}%" if returns_5d else "N/A")
                with col4:
                    vol = kpis.get("rolling_volatility")
                    st.metric("Volatility", f"{vol*100:.2f}%" if vol else "N/A")
                with col5:
                    dd = kpis.get("max_drawdown")
                    st.metric("Max Drawdown", f"{dd*100:.2f}%" if dd else "N/A")

        # Timeseries Section
        if show_timeseries:
            st.subheader("Price History")
            ts_data = fetch_timeseries(selected_symbol, interval, start_str, end_str)
            
            if ts_data.get("rows"):
                rows = ts_data["rows"]
                meta = ts_data.get("meta", {})
                
                # Show cache status
                if meta.get("cached"):
                    st.caption(f"✓ Cached as of {meta.get('last_refreshed', 'unknown')}")
                else:
                    st.caption("No cached data")
                
                # Convert to DataFrame and plot
                df = pd.DataFrame(rows)
                if not df.empty:
                    df["bar_date"] = pd.to_datetime(df["bar_date"])
                    st.line_chart(df.set_index("bar_date")["close"])
                    
                    # Show table
                    with st.expander("View Data Table"):
                        st.dataframe(df, use_container_width=True)
            else:
                st.info("No timeseries data available")


if __name__ == "__main__":
    main()
