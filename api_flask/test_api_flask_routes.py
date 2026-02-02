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
    assert "symbols" in names


def test_metrics_placeholder_response():
    """Removed: placeholder test made no sense with real implementation (tested non-existent symbol but expected 200).
    
    Use test_metrics_not_found for 404 testing and test_metrics_with_real_data for happy path.
    """
    pass


def test_metrics_not_found():
    """GET /metrics/<unknown> should return 404."""
    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/metrics/DOESNOTEXIST")
    assert r.status_code == 404


def test_metrics_with_real_data(monkeypatch):
    """GET /metrics/<symbol> with seed data should return computed KPIs."""
    from analytics import db as adb

    conn = adb.create_connection(":memory:")
    adb.init_schema(conn)
    adb.upsert_instruments(conn, [{"symbol": "TST", "name": "Test"}])
    inst = adb.get_instrument_by_symbol(conn, "TST")

    # seed 25 price bars (enough for default vol_window=20 and ma_window=20)
    rows = [{"bar_date": f"2020-01-{i+1:02d}", "close": 100.0 + i*0.5} for i in range(25)]
    adb.upsert_price_bars(conn, inst["id"], "1d", rows)

    monkeypatch.setattr("analytics.db.create_connection", lambda *a, **k: conn, raising=False)

    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/metrics/TST")
    assert r.status_code == 200
    j = r.get_json()
    assert j["symbol"] == "TST"
    assert j["interval"] == "1d"
    assert j["rows_used"] == 25
    assert "kpis" in j
    kpis = j["kpis"]
    assert "last_close" in kpis
    assert "returns" in kpis
    assert "rolling_volatility" in kpis
    assert "moving_average" in kpis
    assert "max_drawdown" in kpis
    assert "series" in kpis
    assert "meta" in j
    assert j["meta"]["cached"] is True
    assert j["meta"]["last_refreshed"] is not None


def test_metrics_insufficient_data(monkeypatch):
    """GET /metrics/<symbol> with too few rows should return 400."""
    from analytics import db as adb

    conn = adb.create_connection(":memory:")
    adb.init_schema(conn)
    adb.upsert_instruments(conn, [{"symbol": "TST", "name": "Test"}])
    inst = adb.get_instrument_by_symbol(conn, "TST")

    # seed only 5 rows (less than default vol_window=20)
    rows = [{"bar_date": f"2020-01-{i+1:02d}", "close": 100.0} for i in range(5)]
    adb.upsert_price_bars(conn, inst["id"], "1d", rows)

    monkeypatch.setattr("analytics.db.create_connection", lambda *a, **k: conn, raising=False)

    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/metrics/TST")
    assert r.status_code == 400


def test_metrics_series_endpoint(monkeypatch):
    """GET /metrics/<symbol>/series should return time-series overlays."""
    from analytics import db as adb

    conn = adb.create_connection(":memory:")
    adb.init_schema(conn)
    adb.upsert_instruments(conn, [{"symbol": "TST", "name": "Test"}])
    inst = adb.get_instrument_by_symbol(conn, "TST")

    rows = [{"bar_date": f"2020-01-{i+1:02d}", "close": 100.0 + i*0.5} for i in range(25)]
    adb.upsert_price_bars(conn, inst["id"], "1d", rows)

    monkeypatch.setattr("analytics.db.create_connection", lambda *a, **k: conn, raising=False)

    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/metrics/TST/series")
    assert r.status_code == 200
    j = r.get_json()
    assert j["symbol"] == "TST"
    assert j["interval"] == "1d"
    assert "series" in j
    assert "meta" in j
    assert j["meta"]["cached"] is True
    assert j["meta"]["last_refreshed"] is not None
    series = j["series"]
    assert "volatility" in series
    assert "ma" in series
    # series should be list of [date, value] pairs
    assert isinstance(series["volatility"], list)
    assert isinstance(series["ma"], list)


def test_timeseries_with_real_data(monkeypatch):
    """GET /timeseries/<symbol> should return rows + meta when data exists."""
    from analytics import db as adb

    conn = adb.create_connection(":memory:")
    adb.init_schema(conn)
    adb.upsert_instruments(conn, [{"symbol": "TST", "name": "Test"}])
    inst = adb.get_instrument_by_symbol(conn, "TST")

    rows = [{"bar_date": f"2020-01-{i+1:02d}", "close": 100.0 + i} for i in range(3)]
    adb.upsert_price_bars(conn, inst["id"], "1d", rows)

    monkeypatch.setattr("analytics.db.create_connection", lambda *a, **k: conn, raising=False)

    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/timeseries/TST")
    assert r.status_code == 200
    j = r.get_json()
    assert j["symbol"] == "TST"
    assert isinstance(j["rows"], list)
    assert "meta" in j
    assert j["meta"]["cached"] is True
    assert j["meta"]["last_refreshed"] is not None


def test_refresh_endpoint_validation():
    """POST /refresh with missing symbol should return 400."""
    app = create_app(testing=True)
    client = app.test_client()

    r = client.post("/refresh/", json={})
    assert r.status_code == 400


def test_refresh_endpoint_with_seeded_symbol(monkeypatch):
    """POST /refresh with a real symbol should call refresh_symbol and return 200."""
    from analytics import db as adb

    conn = adb.create_connection(":memory:")
    adb.init_schema(conn)
    adb.upsert_instruments(conn, [{"symbol": "AAPL", "name": "Test"}])
    inst = adb.get_instrument_by_symbol(conn, "AAPL")

    # seed some price bars so refresh has data to work with
    rows = [{"bar_date": f"2020-01-{i+1:02d}", "close": 100.0 + i*0.5} for i in range(10)]
    adb.upsert_price_bars(conn, inst["id"], "1d", rows)

    monkeypatch.setattr("analytics.db.create_connection", lambda *a, **k: conn, raising=False)

    app = create_app(testing=True)
    client = app.test_client()

    r = client.post("/refresh/", json={"symbol": "AAPL", "dry_run": True})
    assert r.status_code == 200
    j = r.get_json()
    assert j["symbol"] == "AAPL"
    assert j["dry_run"] is True
    assert "result" in j


def test_refresh_endpoint_invalid_symbol():
    """POST /refresh with non-existent symbol should return 500."""
    app = create_app(testing=True)
    client = app.test_client()

    r = client.post("/refresh/", json={"symbol": "ZZZZ", "dry_run": True})
    assert r.status_code == 500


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


def test_symbols_endpoint(monkeypatch):
    """GET /symbols should return list of available symbols."""
    from analytics import db as adb

    conn = adb.create_connection(":memory:")
    adb.init_schema(conn)
    adb.upsert_instruments(conn, [
        {"symbol": "TST", "name": "Test", "asset_class": "Equity"},
        {"symbol": "BND", "name": "Bonds", "asset_class": "Fixed Income"},
    ])

    monkeypatch.setattr("analytics.db.create_connection", lambda *a, **k: conn, raising=False)

    app = create_app(testing=True)
    client = app.test_client()

    r = client.get("/symbols")
    assert r.status_code == 200
    j = r.get_json()
    assert "symbols" in j
    assert len(j["symbols"]) == 2
    assert j["symbols"][0]["symbol"] == "BND"  # sorted by symbol
    assert j["symbols"][1]["symbol"] == "TST"
