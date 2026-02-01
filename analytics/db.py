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
    params = []
    for r in rows:
        params.append(
            (
                r["symbol"].upper(),
                r.get("name"),
                r.get("asset_class"),
                r.get("currency", "USD"),
                int(r.get("is_active", 1)),
                r.get("yfinance_ticker", r.get("symbol")).upper(),
                r.get("notes"),
                r.get("created_at"),
                r.get("updated_at"),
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
