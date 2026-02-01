"""Fetch raw market data from yfinance.

Responsibilities (MVP):
- Fetch OHLCV time-series from yfinance for a given symbol/interval/range
- Return the raw `pandas.DataFrame` (as close to yfinance output as practical)
  plus a small `meta` dict describing the fetch (source, fetched_at, rows, etc.)
- Minimal shaping only: ensure a `bar_date` column (YYYY-MM-DD) and
  canonical column names that match the DB (`open, high, low, close, adj_close, volume`)

NOTES
- Do NOT perform DB writes or heavy cleaning here — `transform.py` owns that.
- Functions are idempotent and test-friendly.

Example:
>>> df, meta = fetch_price_history('SPY', interval='1d', start='2024-01-01')
>>> assert meta['rows'] > 0

"""
from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Dict, Optional, Tuple

import pandas as pd
import yfinance as yf
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type


_LOG = logging.getLogger(__name__)


# MVP-supported intervals (yfinance accepts more; keep small list for validation)
_SUPPORTED_INTERVALS = {"1d", "1wk", "1mo", "1h"}


class FetchError(RuntimeError):
    pass


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _validate_interval(interval: str) -> None:
    if interval not in _SUPPORTED_INTERVALS:
        raise ValueError(f"unsupported interval '{interval}' (supported: {_SUPPORTED_INTERVALS})")


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
    retry=retry_if_exception_type((FetchError,)),
)
def fetch_price_history(
    symbol: str,
    start: Optional[str] = None,
    end: Optional[str] = None,
    interval: str = "1d",
    include_ticker_info: bool = False,
    timeout: int = 30,
) -> Tuple[pd.DataFrame, Dict]:
    """Fetch price history from yfinance and return (raw_df, meta).

    Minimal shaping performed so the DataFrame can be consumed by the DB
    (index -> `bar_date` column and canonical column names). Heavy cleaning
    (forward-fill, outlier handling, type coercion) belongs in `transform.py`.

    Args:
        symbol: ticker symbol (e.g., 'SPY')
        start, end: ISO date strings (YYYY-MM-DD) or None
        interval: data interval string (default: '1d')
        include_ticker_info: if True, include `ticker.info` in meta (may be slow)
        timeout: network timeout in seconds (passed to yfinance internals)

    Returns:
        df: pandas.DataFrame (index may be DatetimeIndex). A `bar_date` column
            (string YYYY-MM-DD) and canonical OHLCV columns are provided.
        meta: dict with keys: symbol, requested_interval, start, end, fetched_at,
              source, rows, columns, yfinance_ticker, raw_info_keys (if included)

    Raises:
        ValueError on bad inputs
        FetchError on transient / network / yfinance failures
    """
    symbol = symbol.upper().strip()
    _validate_interval(interval)

    if start is not None:
        # basic validation; deeper parsing in transform if needed
        try:
            pd.to_datetime(start)
        except Exception as exc:
            raise ValueError(f"could not parse start='{start}': {exc}") from exc
    if end is not None:
        try:
            pd.to_datetime(end)
        except Exception as exc:
            raise ValueError(f"could not parse end='{end}': {exc}") from exc

    ticker = yf.Ticker(symbol)

    try:
        # history may raise on network errors — surface as FetchError to trigger retry
        df = ticker.history(period=None, interval=interval, start=start, end=end, timeout=timeout)
    except Exception as exc:  # pragma: no cover - network / yfinance variability
        _LOG.exception("yfinance.history failed for %s %s-%s", symbol, start, end)
        raise FetchError(str(exc)) from exc

    if df is None or df.empty:
        # no data returned — surface a clear error
        _LOG.debug("yfinance returned no data: %s %s %s", symbol, start, end)
        raise FetchError(f"no price data returned for symbol={symbol} interval={interval} start={start} end={end}")

    # Minimal shaping: ensure canonical column names and a `bar_date` column
    df_out = df.copy()

    # yfinance usually returns columns: Open, High, Low, Close, Volume, Dividends, Stock Splits, and optionally 'Adj Close'
    # Normalize column names -> lowercase snake_case used by DB
    col_map = {
        "Open": "open",
        "High": "high",
        "Low": "low",
        "Close": "close",
        "Adj Close": "adj_close",
        "Volume": "volume",
    }
    renamed = {}
    for c in df_out.columns:
        if c in col_map:
            renamed[c] = col_map[c]
    df_out = df_out.rename(columns=renamed)

    # Ensure DatetimeIndex -> date-only `bar_date` column (string YYYY-MM-DD)
    if isinstance(df_out.index, pd.DatetimeIndex):
        df_out = df_out.reset_index()
        # prefer the name 'bar_date' for DB ingestion
        df_out = df_out.rename(columns={df_out.columns[0]: "bar_date"})
        # cast to date-only string
        df_out["bar_date"] = pd.to_datetime(df_out["bar_date"]).dt.strftime("%Y-%m-%d")
    else:
        # if index not datetime (rare), try to coerce
        try:
            df_out = df_out.reset_index()
            df_out = df_out.rename(columns={df_out.columns[0]: "bar_date"})
            df_out["bar_date"] = pd.to_datetime(df_out["bar_date"]).dt.strftime("%Y-%m-%d")
        except Exception:
            _LOG.warning("could not coerce index to datetime for symbol=%s", symbol)

    # Keep minimal set of columns that the DB expects; leave extras intact for debugging
    expected_cols = ["bar_date", "open", "high", "low", "close", "adj_close", "volume"]
    present = [c for c in expected_cols if c in df_out.columns]

    meta: Dict = {
        "symbol": symbol,
        "requested_interval": interval,
        "start": start,
        "end": end,
        "fetched_at": _utc_now_iso(),
        "source": "yfinance",
        "rows": int(df_out.shape[0]),
        "columns": list(df_out.columns),
        "present_expected_columns": present,
        "yfinance_ticker": symbol,
    }

    if include_ticker_info:  # pragma: no cover - optional slow path
        try:
            info = ticker.info
            meta["raw_info_keys"] = list(info.keys())[:40]
        except Exception:
            _LOG.debug("failed to fetch ticker.info for %s", symbol)

    _LOG.info("fetched %d rows for %s (%s->%s) — cols: %s", meta["rows"], symbol, start, end, ",".join(meta["columns"]))
    return df_out, meta


# Lightweight CLI for manual testing
if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description="Fetch price history from yfinance (returns CSV to stdout)")
    p.add_argument("symbol")
    p.add_argument("--start")
    p.add_argument("--end")
    p.add_argument("--interval", default="1d")
    args = p.parse_args()
    df, meta = fetch_price_history(args.symbol, start=args.start, end=args.end, interval=args.interval)
    print("# meta:", meta)
    print(df.head().to_csv(index=False))
