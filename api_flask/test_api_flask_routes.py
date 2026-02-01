"""API-route smoke tests (placed inside `api_flask/` to avoid basename collisions).

These are intentionally small, in-process tests that exercise blueprint discovery
and the route skeletons added earlier.
"""
from __future__ import annotations

from api_flask.app import create_app


def test_root_and_blueprints():
    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/")
    assert r.status_code == 200
    assert r.get_json().get("status") == "ok"

    names = {bp.name for bp in app.blueprints.values()}
    assert "metrics" in names
    assert "timeseries" in names
    assert "refresh" in names


def test_metrics_placeholder_response():
    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/metrics/ZZZZ")
    assert r.status_code == 200
    j = r.get_json()
    assert j["symbol"] == "ZZZZ"
    assert "kpis" in j


def test_timeseries_placeholder_response():
    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/timeseries/ZZZZ")
    assert r.status_code == 200
    j = r.get_json()
    assert j["symbol"] == "ZZZZ"
    assert isinstance(j["rows"], list)


def test_refresh_endpoint_validation():
    app = create_app(testing=True)
    client = app.test_client()

    r = client.post("/refresh/", json={})
    assert r.status_code == 400

    r2 = client.post("/refresh/", json={"symbol": "ZZZZ", "dry_run": True})
    assert r2.status_code in (200, 202)
    assert r2.get_json()["symbol"] == "ZZZZ"


def test_health_endpoint_degraded_if_db_fails(monkeypatch):
    """If the DB connection fails, health should report degraded/db.ok=false."""
    from api_flask.app import create_app

    def _boom(*a, **k):
        raise RuntimeError("cannot connect")

    monkeypatch.setattr("analytics.db.create_connection", _boom, raising=False)

    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/health")
    assert r.status_code == 200
    j = r.get_json()
    assert j["status"] == "degraded"
    assert j["checks"]["db"]["ok"] is False


def test_health_endpoint_with_db_ok_and_symbol(monkeypatch):
    """Health should report DB ok and include symbol last_refreshed when present."""
    import pandas as pd
    from analytics import db as adb

    # create an in-memory DB and seed an instrument + one price bar
    conn = adb.create_connection(":memory:")
    adb.init_schema(conn)
    adb.upsert_instruments(conn, [{"symbol": "TST", "name": "Test"}])
    inst = adb.get_instrument_by_symbol(conn, "TST")
    assert inst is not None
    adb.upsert_price_bars(conn, inst["id"], "1d", [{"bar_date": "2020-01-01", "close": 100.0}])

    # patch create_connection to return our in-memory conn
    monkeypatch.setattr("analytics.db.create_connection", lambda *a, **k: conn, raising=False)

    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/health?symbol=TST")
    assert r.status_code == 200
    j = r.get_json()
    assert j["status"] == "ok"
    assert j["checks"]["db"]["ok"] is True
    assert j["checks"]["symbol"]["found"] is True
    # last_refreshed should be present (string ISO timestamp)
    assert j["checks"]["symbol"]["last_refreshed"] is not None
