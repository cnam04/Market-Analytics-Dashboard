"""Developer refresh helper — fetch -> (minimal shape) -> upsert -> refresh_log.

Purpose: small script used for manual/integration testing. Not intended as
production choreography (that belongs in the API layer). Keep responsibilities:
- rely on `analytics.fetch` for retrieval
- perform only minimal shaping required for DB ingestion
- call `analytics.db` upserts and refresh logging

Usage (dev):
  python -m analytics.refresh --symbol SPY --start 2024-01-01

"""
from __future__ import annotations

import argparse
import logging
from typing import Optional

import pandas as pd

from analytics import db
from analytics import fetch as fetch_mod
from analytics import instruments_seed

_LOG = logging.getLogger(__name__)


def refresh_symbol(
    symbol: str,
    db_path: Optional[str] = None,
    interval: str = "1d",
    start: Optional[str] = None,
    end: Optional[str] = None,
    dry_run: bool = False,
    force_seed: bool = False,
) -> dict:
    """Run a developer refresh for a single symbol.

    Returns a summary dict: { symbol, inserted, updated, skipped, rows_fetched, fetched_at, refresh_log_id }
    """
    conn = db.create_connection(db_path)
    db.init_schema(conn)

    inst = db.get_instrument_by_symbol(conn, symbol)
    if inst is None:
        if force_seed:
            # try to seed the instrument from canonical list
            rows = [r for r in instruments_seed.get_seed_rows() if r["symbol"] == symbol.upper()]
            if not rows:
                raise ValueError(f"symbol {symbol} not found in canonical seed list")
            db.upsert_instruments(conn, rows)
            inst = db.get_instrument_by_symbol(conn, symbol)
        else:
            raise ValueError(f"instrument '{symbol}' not present in instruments table (use --force-seed to seed)")

    # 1) fetch (may raise FetchError)
    df, meta = fetch_mod.fetch_price_history(symbol, start=start, end=end, interval=interval)

    # 2) minimal shaping to match DB expectations
    # ensure required columns exist
    required = {"bar_date", "close"}
    if not required.issubset(set(df.columns)):
        raise RuntimeError(f"fetch returned DataFrame missing required columns: {required - set(df.columns)}")

    # optionally fill adj_close if missing (simple fallback: copy close)
    if "adj_close" not in df.columns:
        df["adj_close"] = pd.NA

    # limit the columns to the DB-friendly set (keep extras for debugging)
    write_cols = [c for c in ["bar_date", "open", "high", "low", "close", "adj_close", "volume"] if c in df.columns]
    df_to_write = df[write_cols].copy()

    summary = dict(symbol=symbol.upper(), rows_fetched=int(df.shape[0]), interval=interval)
    if dry_run:
        summary.update({"dry_run": True, "columns": list(df.columns)})
        return summary

    # 3) upsert into price_bars
    inserted, updated, skipped = db.upsert_price_bars(conn, inst["id"], interval, df_to_write.to_dict(orient="records"), source=meta.get("source", "yfinance"), fetched_at=meta.get("fetched_at"))
    summary.update({"inserted": inserted, "updated": updated, "skipped": skipped, "fetched_at": meta.get("fetched_at")})

    # 4) write refresh log (best-effort)
    try:
        log_id = db.record_refresh_log(conn, inst["id"], interval, start, end, inserted, updated, status="SUCCESS")
        summary["refresh_log_id"] = log_id
    except Exception as exc:  # pragma: no cover - DB errors are rare in tests
        _LOG.exception("failed to write refresh_log: %s", exc)
        # do not fail the entire operation if logging fails
        summary["refresh_log_id"] = None

    return summary


def _parse_args(argv=None):
    p = argparse.ArgumentParser(description="Developer refresh: fetch -> minimal-shape -> upsert price_bars")
    p.add_argument("--db", default=None, help="path to sqlite db (default: analytics.db.DEFAULT_DB_PATH)")
    p.add_argument("--symbol", required=True, help="symbol to refresh")
    p.add_argument("--interval", default="1d")
    p.add_argument("--start", help="start date YYYY-MM-DD")
    p.add_argument("--end", help="end date YYYY-MM-DD")
    p.add_argument("--dry-run", action="store_true", help="do everything except write to DB")
    p.add_argument("--force-seed", action="store_true", help="seed the instrument from canonical list if missing")
    return p.parse_args(argv)


def _main(argv=None):
    args = _parse_args(argv)
    try:
        summary = refresh_symbol(
            args.symbol,
            db_path=args.db,
            interval=args.interval,
            start=args.start,
            end=args.end,
            dry_run=args.dry_run,
            force_seed=args.force_seed,
        )
        print("REFRESH SUMMARY:")
        for k, v in summary.items():
            print(f"  {k}: {v}")
        return 0
    except Exception as exc:
        logging.exception("refresh failed: %s", exc)
        print(f"ERROR: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(_main())
