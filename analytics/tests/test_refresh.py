import sys
from pathlib import Path
import pandas as pd

# Ensure project root is on sys.path so `import analytics` works in all pytest collection modes
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analytics import db, refresh


def _fake_fetch(symbol, **kwargs):
    df = pd.DataFrame(
        {
            "bar_date": ["2024-01-01"],
            "open": [10.0],
            "high": [11.0],
            "low": [9.0],
            "close": [10.0],
            "volume": [100],
        }
    )
    meta = {"source": "test", "fetched_at": "2024-01-02T00:00:00Z"}
    return df, meta


def test_refresh_dry_run_returns_preview(monkeypatch):
    monkeypatch.setattr("analytics.fetch.fetch_price_history", _fake_fetch)
    summary = refresh.refresh_symbol("SPY", dry_run=True)
    assert summary.get("dry_run") is True
    assert "columns" in summary or "rows_preview" in summary


def test_refresh_idempotent(tmp_path, monkeypatch):
    db_path = str(tmp_path / "test.db")
    conn = db.create_connection(db_path)
    db.init_schema(conn)

    # seed instrument
    db.upsert_instruments(conn, [{"symbol": "FOO", "name": "Foo", "currency": "USD"}])

    monkeypatch.setattr("analytics.fetch.fetch_price_history", _fake_fetch)

    summary1 = refresh.refresh_symbol("FOO", db_path=db_path)
    summary2 = refresh.refresh_symbol("FOO", db_path=db_path)

    assert summary1["inserted"] == 1
    assert summary2["inserted"] == 0
