"""SQLite helpers and schema management for Market Analytics Dashboard.

Responsibilities:
- Create/connect to the SQLite DB used by the app
- Initialize the MVP schema (idempotent)
- Lightweight helpers for upserting and reading `instruments`

This module intentionally does NOT contain domain data (see `instruments_seed.py`).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

# Default DB file for MVP (placed in top-level `data/` directory for easier access)
DEFAULT_DB_PATH = Path("data/market.db")

_SCHEMA_VERSION = 1

_CREATE_TABLES_SQL = [
    # instruments
    """
    CREATE TABLE IF NOT EXISTS instruments (
        id INTEGER PRIMARY KEY,
        symbol TEXT UNIQUE NOT NULL,
        name TEXT,
        asset_class TEXT,
        currency TEXT,
        is_active INTEGER NOT NULL DEFAULT 1,
        yfinance_ticker TEXT,
        notes TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """,

    # price_bars (simplified for MVP)
    """
    CREATE TABLE IF NOT EXISTS price_bars (
        instrument_id INTEGER NOT NULL,
        interval TEXT NOT NULL,
        bar_date TEXT NOT NULL,
        open REAL,
        high REAL,
        low REAL,
        close REAL NOT NULL,
        adj_close REAL,
        volume REAL,
        source TEXT NOT NULL DEFAULT 'yfinance',
        fetched_at TEXT NOT NULL,
        UNIQUE(instrument_id, interval, bar_date)
    );
    """,

    # refresh log
    """
    CREATE TABLE IF NOT EXISTS refresh_log (
        id INTEGER PRIMARY KEY,
        instrument_id INTEGER NOT NULL,
        interval TEXT NOT NULL,
        start_date TEXT,
        end_date TEXT,
        rows_inserted INTEGER NOT NULL DEFAULT 0,
        rows_updated INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL,
        error_message TEXT,
        created_at TEXT NOT NULL
    );
    """,

    # optional cached metrics snapshot
    """
    CREATE TABLE IF NOT EXISTS metrics_snapshot (
        id INTEGER PRIMARY KEY,
        instrument_id INTEGER NOT NULL,
        interval TEXT NOT NULL,
        window INTEGER NOT NULL,
        as_of_date TEXT NOT NULL,
        kpis_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(instrument_id, interval, window, as_of_date)
    );
    """,

    # schema versioning (very small)
    """
    CREATE TABLE IF NOT EXISTS schema_version (
        version INTEGER NOT NULL,
        applied_at TEXT NOT NULL
    );
    """,

    # useful index for price range queries
    """
    CREATE INDEX IF NOT EXISTS idx_price_bars_instrument_interval_date
      ON price_bars (instrument_id, interval, bar_date);
    """,
]


def create_connection(db_path: Optional[Path | str] = None, enable_fk: bool = True) -> sqlite3.Connection:
    """Return a sqlite3.Connection. Creates parent directories if needed.

    Args:
        db_path: path to sqlite file (defaults to `DEFAULT_DB_PATH`)
        enable_fk: enable PRAGMA foreign_keys (default True)
    """
    path = Path(db_path or DEFAULT_DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    if enable_fk:
        conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Create MVP schema if it does not exist and record schema version.

    Idempotent and safe to call at app startup.
    """
    cur = conn.cursor()
    for sql in _CREATE_TABLES_SQL:
        cur.executescript(sql)
    # record schema version if not present
    cur.execute("SELECT COUNT(1) FROM schema_version WHERE version = ?", (_SCHEMA_VERSION,))
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, datetime('now'))",
            (_SCHEMA_VERSION,),
        )
    conn.commit()


# -----------------------------
# Instruments helpers
# -----------------------------

def _existing_symbols(conn: sqlite3.Connection, symbols: Iterable[str]) -> set:
    cur = conn.execute(
        "SELECT symbol FROM instruments WHERE symbol IN ({})".format(
            ",".join(["?"] * len(list(symbols)))
        ),
        tuple([s.upper() for s in symbols]),
    )
    return {row["symbol"] for row in cur.fetchall()}


def upsert_instruments(conn: sqlite3.Connection, rows: Iterable[Dict]) -> Tuple[int, int]:
    """Upsert instrument rows.

    Args:
        conn: open sqlite connection
        rows: iterable of dicts with keys matching the `instruments` table

    Returns:
        (inserted_count, updated_count)

    Notes:
    - Counts are computed by checking existing symbols before the operation.
    - Uses `ON CONFLICT(symbol) DO UPDATE` so repeated runs are idempotent.
    """
    rows = list(rows)
    if not rows:
        return 0, 0
    symbols = [r["symbol"].upper() for r in rows]
    existing = _existing_symbols(conn, symbols)
    inserted = 0
    updated = 0
    cur = conn.cursor()
    sql = (
        """
        INSERT INTO instruments
          (symbol, name, asset_class, currency, is_active, yfinance_ticker, notes, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(symbol) DO UPDATE SET
          name=excluded.name,
          asset_class=excluded.asset_class,
          currency=excluded.currency,
          is_active=excluded.is_active,
          yfinance_ticker=excluded.yfinance_ticker,
          notes=excluded.notes,
          updated_at=excluded.updated_at
        ;
        """
    )
    from datetime import datetime, timezone

    params = []
    # timezone-aware UTC timestamp, formatted with trailing Z
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    for r in rows:
        created_at = r.get("created_at") or now
        updated_at = r.get("updated_at") or now
        params.append(
            (
                r["symbol"].upper(),
                r.get("name"),
                r.get("asset_class"),
                r.get("currency", "USD"),
                int(r.get("is_active", 1)),
                (r.get("yfinance_ticker", r.get("symbol")) or r["symbol"]).upper(),
                r.get("notes"),
                created_at,
                updated_at,
            )
        )
    cur.executemany(sql, params)
    # compute counts based on existence prior to upsert
    inserted = sum(1 for s in symbols if s not in existing)
    updated = sum(1 for s in symbols if s in existing)
    conn.commit()
    return inserted, updated


def fetch_all_instruments(conn: sqlite3.Connection) -> List[Dict]:
    cur = conn.execute(
        "SELECT id, symbol, name, asset_class, currency, is_active, yfinance_ticker, notes, created_at, updated_at FROM instruments ORDER BY symbol"
    )
    return [dict(r) for r in cur.fetchall()]


def get_instrument_by_symbol(conn: sqlite3.Connection, symbol: str) -> Optional[Dict]:
    cur = conn.execute(
        "SELECT id, symbol, name, asset_class, currency, is_active, yfinance_ticker, notes, created_at, updated_at FROM instruments WHERE symbol = ?",
        (symbol.upper(),),
    )
    row = cur.fetchone()
    return dict(row) if row else None


def get_price_bars_df(
    conn: sqlite3.Connection,
    *,
    symbol: Optional[str] = None,
    instrument_id: Optional[int] = None,
    interval: str = "1d",
    start: Optional[str] = None,
    end: Optional[str] = None,
    limit: Optional[int] = None,
)   -> "pd.DataFrame":
    """Return a pandas.DataFrame of price bars for metrics/serving.

    - Either `symbol` or `instrument_id` must be provided. If both are
      provided, `instrument_id` takes precedence.
    - `start` / `end` are optional ISO dates (inclusive).
    - Returned DataFrame always contains at least the columns:
      ['bar_date','open','high','low','close','adj_close','volume'] when present
      in the DB; missing columns are added as nulls to preserve schema.

    The DataFrame is sorted by `bar_date` ascending and `bar_date` is a
    timezone-naive pandas.Timestamp column suitable for downstream metrics.
    """
    import pandas as pd

    if instrument_id is None and symbol is None:
        raise ValueError("either instrument_id or symbol must be provided")

    if instrument_id is None:
        inst = get_instrument_by_symbol(conn, symbol)
        if not inst:
            raise ValueError(f"symbol not found: {symbol}")
        instrument_id = inst["id"]

    sql = [
        "SELECT bar_date, open, high, low, close, adj_close, volume, source, fetched_at",
        "FROM price_bars",
        "WHERE instrument_id = ? AND interval = ?",
    ]
    params: list = [instrument_id, interval]
    if start:
        sql.append("AND bar_date >= ?")
        params.append(start)
    if end:
        sql.append("AND bar_date <= ?")
        params.append(end)
    sql.append("ORDER BY bar_date ASC")
    if limit:
        sql.append("LIMIT ?")
        params.append(int(limit))

    q = " ".join(sql)
    cur = conn.execute(q, tuple(params))
    rows = [dict(r) for r in cur.fetchall()]
    if not rows:
        # return empty frame with canonical columns
        cols = ["bar_date", "open", "high", "low", "close", "adj_close", "volume"]
        return pd.DataFrame(columns=cols)

    df = pd.DataFrame(rows)
    # coerce and normalize
    df["bar_date"] = pd.to_datetime(df["bar_date"]).dt.tz_localize(None)
    # ensure canonical columns exist
    for c in ["open", "high", "low", "close", "adj_close", "volume"]:
        if c not in df.columns:
            df[c] = pd.NA

    # keep stable column order for callers
    cols = ["bar_date", "open", "high", "low", "close", "adj_close", "volume", "source", "fetched_at"]
    df = df.loc[:, [c for c in cols if c in df.columns]]
    return df


# -----------------------------
# Price bars + refresh-log helpers
# -----------------------------

def upsert_price_bars(
    conn: sqlite3.Connection,
    instrument_id: int,
    interval: str,
    rows: Iterable[Dict],
    source: str = "yfinance",
    fetched_at: Optional[str] = None,
) -> Tuple[int, int, int]:
    """Upsert price bars for an instrument+interval.

    Args:
        conn: open sqlite connection
        instrument_id: instruments.id
        interval: data interval (e.g., '1d')
        rows: iterable of dict-like objects with at least `bar_date` and `close`
        source: provenance string (defaults to 'yfinance')
        fetched_at: ISO timestamp to store in `fetched_at` (defaults to now())

    Returns:
        (inserted, updated, skipped)

    Behavior:
    - Compares incoming rows to existing rows for the same (instrument_id, interval, bar_date).
    - Only performs INSERT/UPDATE for rows that are new or whose OHLCV values differ.
    - Skips identical rows (counts as `skipped`).

    Note: this function is intentionally synchronous and simple for the MVP.
    """
    import pandas as pd
    from datetime import datetime

    from datetime import timezone
    fetched_at = fetched_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    rows = list(rows)
    if not rows:
        return 0, 0, 0

    # normalize possible DataFrame input
    if isinstance(rows, pd.DataFrame):
        df = rows
        rows = df.to_dict(orient="records")

    # require bar_date and close at minimum
    for r in rows:
        if "bar_date" not in r or "close" not in r:
            raise ValueError("each price-bar row must contain at least 'bar_date' and 'close'")

    bar_dates = [r["bar_date"] for r in rows]

    # fetch existing rows for these dates
    placeholder = ",".join(["?"] * len(bar_dates))
    cur = conn.execute(
        f"SELECT bar_date, open, high, low, close, adj_close, volume FROM price_bars WHERE instrument_id = ? AND interval = ? AND bar_date IN ({placeholder})",
        tuple([instrument_id, interval] + bar_dates),
    )
    existing = {row["bar_date"]: (row["open"], row["high"], row["low"], row["close"], row["adj_close"], row["volume"]) for row in cur.fetchall()}

    to_write = []
    inserted = 0
    updated = 0
    skipped = 0

    for r in rows:
        key = r["bar_date"]
        vals = (
            _none_to_float(r.get("open")),
            _none_to_float(r.get("high")),
            _none_to_float(r.get("low")),
            _none_to_float(r.get("close")),
            _none_to_float(r.get("adj_close")),
            _none_to_float(r.get("volume")),
        )
        if key not in existing:
            inserted += 1
            to_write.append((instrument_id, interval, key, *vals, source, fetched_at))
        else:
            if _row_values_differ(existing[key], vals):
                updated += 1
                to_write.append((instrument_id, interval, key, *vals, source, fetched_at))
            else:
                skipped += 1

    if to_write:
        sql = (
            """
            INSERT INTO price_bars
              (instrument_id, interval, bar_date, open, high, low, close, adj_close, volume, source, fetched_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(instrument_id, interval, bar_date) DO UPDATE SET
              open=excluded.open,
              high=excluded.high,
              low=excluded.low,
              close=excluded.close,
              adj_close=excluded.adj_close,
              volume=excluded.volume,
              source=excluded.source,
              fetched_at=excluded.fetched_at
            ;
            """
        )
        cur = conn.cursor()
        cur.executemany(sql, to_write)
        conn.commit()

    return inserted, updated, skipped


def _none_to_float(v):
    if v is None:
        return None
    try:
        return float(v)
    except Exception:
        return None


def _row_values_differ(existing_tuple, incoming_tuple, tol: float = 1e-12) -> bool:
    """Compare two (open,high,low,close,adj_close,volume) tuples for inequality.

    Uses a small tolerance for floats; treats None as distinct from numeric.
    """
    for a, b in zip(existing_tuple, incoming_tuple):
        if a is None and b is None:
            continue
        if a is None or b is None:
            return True
        # numeric comparison
        try:
            if abs(float(a) - float(b)) > tol:
                return True
        except Exception:
            # fallback to direct comparison
            if a != b:
                return True
    return False


def record_refresh_log(
    conn: sqlite3.Connection,
    instrument_id: int,
    interval: str,
    start_date: Optional[str],
    end_date: Optional[str],
    rows_inserted: int,
    rows_updated: int,
    status: str = "SUCCESS",
    error_message: Optional[str] = None,
) -> int:
    """Insert a refresh_log row and return the inserted id."""
    cur = conn.execute(
        """
        INSERT INTO refresh_log (instrument_id, interval, start_date, end_date, rows_inserted, rows_updated, status, error_message, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        """,
        (instrument_id, interval, start_date, end_date, rows_inserted, rows_updated, status, error_message),
    )
    conn.commit()
    return cur.lastrowid


def get_last_refreshed(conn: sqlite3.Connection, instrument_id: int, interval: str) -> Optional[str]:
    """Return the latest `fetched_at` value for the given instrument+interval, or None."""
    cur = conn.execute(
        "SELECT MAX(fetched_at) as last FROM price_bars WHERE instrument_id = ? AND interval = ?",
        (instrument_id, interval),
    )
    row = cur.fetchone()
    return row["last"] if row and row["last"] is not None else None
