"""Runnable seeder for the `instruments` table.

This script coordinates `analytics.instruments_seed` (data) and `analytics.db`
(schema + helpers). It is intentionally small and safe (idempotent by default).

Usages:
  - programmatic: from analytics.seed_instruments import seed_instruments
  - CLI: `python -m analytics.seed_instruments --db data/market.db`

Options:
  --db PATH       path to sqlite DB (default: data/market.db)
  --dry-run       print summary and example CSV but do not write DB
  --symbols S1 S2 optional list of symbols to seed (subset)
  --show-csv      print CSV output
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterable, List, Optional

from analytics import db
from analytics.instruments_seed import get_seed_rows, sql_insert_statements, to_csv_lines


def seed_instruments(
    db_path: Optional[Path | str] = None,
    symbols: Optional[Iterable[str]] = None,
    dry_run: bool = False,
) -> dict:
    """Seed canonical instruments into the SQLite DB.

    Returns a summary dict: { inserted, updated, total }.
    """
    rows = get_seed_rows()
    if symbols:
        syms = {s.upper() for s in symbols}
        rows = [r for r in rows if r["symbol"].upper() in syms]
    summary = {"inserted": 0, "updated": 0, "total": len(rows)}

    if dry_run:
        print("DRY RUN — would seed the following instruments:\n")
        for line in to_csv_lines(rows):
            print(line)
        return summary

    conn = db.create_connection(db_path)
    db.init_schema(conn)
    ins, upd = db.upsert_instruments(conn, rows)
    summary.update({"inserted": ins, "updated": upd})
    print(f"Seeded instruments to {db_path or db.DEFAULT_DB_PATH} — inserted={ins} updated={upd} total={len(rows)}")
    return summary


def _parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="seed_instruments.py", description="Seed instruments into SQLite DB")
    p.add_argument("--db", default=str(db.DEFAULT_DB_PATH), help="path to sqlite db file")
    p.add_argument("--dry-run", action="store_true", help="print CSV and exit")
    p.add_argument("--show-csv", action="store_true", help="print CSV output and exit")
    p.add_argument("--symbols", nargs="*", help="optional subset of symbols to seed")
    return p.parse_args(argv)


def _main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)
    if args.show_csv:
        rows = get_seed_rows()
        for l in to_csv_lines(rows):
            print(l)
        return 0

    summary = seed_instruments(db_path=args.db, symbols=args.symbols, dry_run=args.dry_run)
    # simple CLI exit status
    return 0 if summary["total"] > 0 else 2


if __name__ == "__main__":
    raise SystemExit(_main())
