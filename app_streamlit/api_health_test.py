"""Market Analytics Dashboard - Streamlit UI.

Simple dashboard to view market metrics, timeseries, and health status.
"""
from __future__ import annotations

import os
from typing import Optional

import requests
import streamlit as st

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


def main():
    st.set_page_config(page_title="Market Analytics", layout="wide")
    st.title("Market Analytics Dashboard")

    # API Status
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


if __name__ == "__main__":
    main()
