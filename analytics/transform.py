"""Clean and normalize price-bar DataFrames for DB ingestion.

Goals (MVP):
- Keep the surface area small and well-tested: date normalization, type coercion,
  missing-value strategy, dedup/sort, and minimal derived columns (e.g., fill
  missing `adj_close` from `close` when appropriate).
- Provide helpers that return rows ready for `db.upsert_price_bars()`.
- Fail fast with clear exceptions for invalid input (useful for tests).

Design notes:
- This module does NOT fetch data or write to DB.
- Default missing-value strategy: forward-fill then drop remaining NA rows.

Exports:
- clean_price_bars(df, *, require_non_empty=False, ffill_limit=None, dedupe_keep='last') -> pd.DataFrame
- validate_price_bars(df) -> None  (raises ValueError on invalid frames)
- prepare_price_bar_rows(df) -> List[Dict]  (rows suitable for DB upsert)

Example:
>>> df_raw, meta = fetch_price_history('SPY', start='2024-01-01')
>>> df_clean = clean_price_bars(df_raw)
>>> rows = prepare_price_bar_rows(df_clean)
"""
from __future__ import annotations

from datetime import datetime
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd


_REQUIRED_COLS = {"bar_date", "close"}
_DB_COL_ORDER = ["bar_date", "open", "high", "low", "close", "adj_close", "volume"]


def _to_date_str(val) -> Optional[str]:
    if pd.isna(val):
        return None
    return pd.to_datetime(val).strftime("%Y-%m-%d")


def validate_price_bars(df: pd.DataFrame) -> None:
    """Validate minimal assumptions about a price-bars DataFrame.

    Raises ValueError with a helpful message when validation fails.
    """
    if not isinstance(df, pd.DataFrame):
        raise ValueError("input must be a pandas.DataFrame")

    missing = _REQUIRED_COLS - set(df.columns)
    if missing:
        raise ValueError(f"missing required columns: {sorted(missing)}")

    # bar_date must be parseable
    try:
        pd.to_datetime(df["bar_date"], errors="raise")
    except Exception as exc:
        raise ValueError(f"bar_date column must contain parseable dates: {exc}") from exc

    # duplicates are allowed at fetch stage but should be highlighted
    if df["bar_date"].duplicated().any():
        # not fatal here — transform will dedupe by default — but warn via exception
        raise ValueError("duplicate bar_date values detected; run clean_price_bars() with dedupe_keep")


def _coerce_numeric(df: pd.DataFrame, cols: Iterable[str]) -> pd.DataFrame:
    for c in cols:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def clean_price_bars(
    df: pd.DataFrame,
    *,
    require_non_empty: bool = False,
    ffill_limit: Optional[int] = None,
    dedupe_keep: str = "last",
    dropna_subset: Optional[Iterable[str]] = ("close", "bar_date"),
    enforce_schema_columns: bool = True,
) -> pd.DataFrame:
    """Normalize and clean a raw price-bars DataFrame.

    New parameter:
    - enforce_schema_columns: if True, always return the exact set and order of
      columns in `_DB_COL_ORDER`. Missing columns will be present with nulls.

    Steps performed (in order):
    1. Accept DataFrame produced by `fetch_price_history` (may contain extra cols).
    2. Ensure `bar_date` exists and coerce to DATE string `YYYY-MM-DD`.
    3. Coerce numeric columns to floats (open/high/low/close/adj_close/volume).
    4. Sort by `bar_date` ascending and deduplicate (keep `dedupe_keep`).
    5. Forward-fill numeric gaps (configurable `ffill_limit`) then drop rows missing
       required `dropna_subset` columns.
    6. If `adj_close` missing entirely, fill from `close` (best-effort fallback).

    Args:
        df: raw DataFrame from `fetch_price_history`
        require_non_empty: raise if resulting frame is empty
        ffill_limit: max consecutive NaNs to forward-fill (None => no limit)
        dedupe_keep: one of 'first' or 'last' when removing duplicate `bar_date`
        dropna_subset: columns that must remain non-null after filling
        enforce_schema_columns: always return `_DB_COL_ORDER` (introduce nulls when needed)

    Returns:
        cleaned DataFrame with at minimum the columns in `_DB_COL_ORDER` (where present).

    Raises:
        ValueError for invalid inputs or when `require_non_empty` is True and the
        cleaned result is empty.
    """
    if not isinstance(df, pd.DataFrame):
        raise ValueError("input must be a pandas.DataFrame")

    working = df.copy()

    # If the fetched DF uses a DatetimeIndex and no explicit bar_date column,
    # reset and name the column `bar_date`.
    if isinstance(working.index, pd.DatetimeIndex) and "bar_date" not in working.columns:
        working = working.reset_index()
        working = working.rename(columns={working.columns[0]: "bar_date"})

    if "bar_date" not in working.columns:
        raise ValueError("missing required column 'bar_date'")

    # normalize bar_date -> YYYY-MM-DD strings
    working["bar_date"] = pd.to_datetime(working["bar_date"], errors="coerce").dt.strftime("%Y-%m-%d")

    # coerce numeric types; keep extras untouched
    numeric_cols = ["open", "high", "low", "close", "adj_close", "volume"]
    working = _coerce_numeric(working, numeric_cols)

    # sort and dedupe
    working = working.sort_values("bar_date", ascending=True)
    if working["bar_date"].duplicated().any():
        if dedupe_keep not in {"first", "last"}:
            raise ValueError("dedupe_keep must be 'first' or 'last'")
        working = working.drop_duplicates(subset=["bar_date"], keep=dedupe_keep)

    # forward-fill numeric gaps (only use numeric columns that are present to avoid KeyError)
    present_numeric = [c for c in numeric_cols if c in working.columns]
    if present_numeric:
        if ffill_limit is None:
            working[present_numeric] = working[present_numeric].ffill()
        else:
            working[present_numeric] = working[present_numeric].ffill(limit=ffill_limit)

    # If adj_close is entirely missing, fallback to close for that column (helps many ETFs)
    if "adj_close" not in working.columns or working["adj_close"].isna().all():
        if "close" in working.columns:
            working["adj_close"] = working["close"]

    # drop rows missing required values
    if dropna_subset is not None:
        working = working.dropna(subset=list(dropna_subset))

    # final projection to DB-friendly columns (preserve any extras in the DataFrame)
    cols_to_keep = [c for c in _DB_COL_ORDER if c in working.columns]

    # when enforce_schema_columns=True we must return all DB columns (introduce nulls)
    if enforce_schema_columns:
        for c in _DB_COL_ORDER:
            if c not in working.columns:
                working[c] = pd.NA
        cols_to_keep = list(_DB_COL_ORDER)

    cleaned = working.loc[:, cols_to_keep].copy()

    if cleaned.empty and require_non_empty:
        raise ValueError("cleaned DataFrame is empty after applying fill/drop rules")

    # sanity: ensure bar_date sorted + unique
    if not cleaned["bar_date"].is_monotonic_increasing:
        cleaned = cleaned.sort_values("bar_date").reset_index(drop=True)
    else:
        cleaned = cleaned.reset_index(drop=True)

    return cleaned


def prepare_price_bar_rows(df: pd.DataFrame) -> List[Dict]:
    """Convert a cleaned price-bars DataFrame into a list of dicts for DB upsert.

    - Ensures column ordering and converts NaNs to None for SQLite compatibility.
    - Caller should run `clean_price_bars()` first.
    """
    if not isinstance(df, pd.DataFrame):
        raise ValueError("input must be a pandas.DataFrame")

    # ensure bar_date present and formatted
    if "bar_date" not in df.columns:
        raise ValueError("bar_date column required")

    rows: List[Dict] = []
    for _, r in df.iterrows():
        row = {}
        for c in _DB_COL_ORDER:
            if c in df.columns:
                v = r.get(c)
                if pd.isna(v):
                    row[c] = None
                else:
                    # volume should be an int when present
                    if c == "volume":
                        try:
                            row[c] = int(v)
                        except Exception:
                            row[c] = float(v)
                    else:
                        row[c] = float(v) if c != "bar_date" else str(v)
        rows.append(row)
    return rows


# -----------------
# Small convenience functions for tests / REPL
# -----------------

def transform_and_prepare(df: pd.DataFrame, **kwargs) -> Tuple[pd.DataFrame, List[Dict]]:
    """Run full transform pipeline and return (cleaned_df, rows).

    Convenience wrapper used by tests and the CLI during development.
    """
    cleaned = clean_price_bars(df, **kwargs)
    rows = prepare_price_bar_rows(cleaned)
    return cleaned, rows


__all__ = [
    "clean_price_bars",
    "validate_price_bars",
    "prepare_price_bar_rows",
    "transform_and_prepare",
]
