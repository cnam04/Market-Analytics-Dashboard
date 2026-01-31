# SQLite schema & data lifecycle (MVP)

## Purpose
Persist cleaned market data for repeatable demos and to avoid repeated yfinance calls during development.

**DB file (MVP):** `data/processed/market.db` (single-file SQLite)

---

## Design principles
- Small, explicit schema
- Upserts to avoid duplicates
- Track provenance (`source`, `fetched_at`) and `last_refreshed`
- Keep optional cached-metrics separate from raw/cleaned bars

---

## Tables (concise reference)

### `instruments`
| column | type | notes |
|---|---:|---|
| id | INTEGER PK | |
| symbol | TEXT UNIQUE NOT NULL | e.g., `SPY` |
| name | TEXT | optional |
| asset_class | TEXT | `ETF`, `FUTURE`, `INDEX` |
| currency | TEXT | optional |
| is_active | INTEGER DEFAULT 1 | 0/1 |
| created_at | TEXT NOT NULL | ISO timestamp |
| updated_at | TEXT NOT NULL | ISO timestamp |

### `price_bars`
| column | type | notes |
|---|---:|---|
| instrument_id | INTEGER NOT NULL | FK -> instruments.id |
| interval | TEXT NOT NULL | e.g., `1d` |
| bar_date | TEXT NOT NULL | `YYYY-MM-DD` (date only) |
| open, high, low | REAL | nullable |
| close | REAL NOT NULL | |
| adj_close | REAL | nullable |
| volume | REAL | nullable |
| source | TEXT NOT NULL DEFAULT 'yfinance' | provenance |
| fetched_at | TEXT NOT NULL | timestamp when pulled |

- Unique constraint: `UNIQUE(instrument_id, interval, bar_date)`
- Index: `idx_price_bars_instrument_interval_date (instrument_id, interval, bar_date)`
- Optional index for range queries: `bar_date`

### `refresh_log` (optional)
| column | notes |
|---|---|
| id | PK |
| instrument_id | FK |
| interval | text |
| start_date / end_date | text |
| rows_inserted / rows_updated | integers |
| status | `SUCCESS` / `FAIL` |
| error_message | text nullable |
| created_at | timestamp |

### `metrics_snapshot` (optional cache)
- Key: `(instrument_id, interval, window, as_of_date)`
- Payload: `kpis_json` (compact JSON string)

---

## Example CREATE (SQLite)
```sql
CREATE TABLE IF NOT EXISTS instruments (
  id INTEGER PRIMARY KEY,
  symbol TEXT UNIQUE NOT NULL,
  name TEXT,
  asset_class TEXT,
  currency TEXT,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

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
```

---

## Ingestion & upsert strategy
1. Fetch from yfinance → produce cleaned DataFrame
2. Resolve `instrument_id` from `symbol` (insert if missing)
3. Upsert each `bar_date` by unique key (instrument_id, interval, bar_date)
4. Record rows_inserted / rows_updated in `refresh_log`

Notes: count `rows_updated` only when values change (helps auditing).

---

## Staleness policy (MVP)
- Manual refresh only (UI button)
- API exposes `meta.last_refreshed` and `meta.cached`

---

## Migrations / schema versioning (simple)
- On startup: `CREATE TABLE IF NOT EXISTS schema_version (version INTEGER, applied_at TEXT)`
- For MVP: run idempotent `CREATE TABLE IF NOT EXISTS` statements; add migrations only when necessary.

---
