from datetime import datetime, timezone

from analytics import db


def _parse_z(ts: str) -> datetime:
    """Parse ISO8601 ending with Z into a timezone-aware datetime."""
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def test_upsert_instruments_sets_timezone_aware_timestamps(tmp_path):
    db_path = str(tmp_path / "test.db")
    conn = db.create_connection(db_path)
    db.init_schema(conn)

    rows = [{"symbol": "TZ1", "name": "TZ One", "currency": "USD"}]
    inserted, updated = db.upsert_instruments(conn, rows)
    assert inserted == 1

    got = db.get_instrument_by_symbol(conn, "TZ1")
    assert got is not None
    assert got["created_at"].endswith("Z")
    parsed = _parse_z(got["created_at"])
    assert parsed.tzinfo is not None and parsed.tzinfo.utcoffset(parsed).total_seconds() == 0


def test_upsert_price_bars_defaults_fetched_at_to_utc(tmp_path):
    db_path = str(tmp_path / "test.db")
    conn = db.create_connection(db_path)
    db.init_schema(conn)

    # seed instrument
    db.upsert_instruments(conn, [{"symbol": "BAR1", "name": "Bar 1", "currency": "USD"}])
    inst = db.get_instrument_by_symbol(conn, "BAR1")
    assert inst is not None

    rows = [{"bar_date": "2024-01-01", "close": 1.0}]
    inserted, updated, skipped = db.upsert_price_bars(conn, inst["id"], "1d", rows)
    assert inserted == 1

    cur = conn.execute("SELECT fetched_at FROM price_bars WHERE instrument_id = ?", (inst["id"],))
    fetched_at = cur.fetchone()[0]
    assert fetched_at.endswith("Z")
    parsed = _parse_z(fetched_at)
    assert parsed.tzinfo is not None and parsed.tzinfo.utcoffset(parsed).total_seconds() == 0
