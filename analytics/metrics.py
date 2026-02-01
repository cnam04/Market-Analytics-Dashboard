"""Market metrics used by the API and Streamlit UI.

Design goals:
- Small, well-documented functions that accept a `DataFrame` of price bars
  (with `bar_date` and `close`) and return JSON-serializable results.
- Keep behavior deterministic for edge-cases (insufficient data -> NaN).
- Provide a `compute_kpis()` helper that returns both scalar KPIs and
  optional series for chart overlays.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import sqrt
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd


def _ensure_df(df: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(df, pd.DataFrame):
        raise ValueError("input must be a pandas.DataFrame")
    if "bar_date" not in df.columns:
        raise ValueError("data frame must contain 'bar_date' column")
    if "close" not in df.columns:
        raise ValueError("data frame must contain 'close' column")

    out = df.copy()
    out["bar_date"] = pd.to_datetime(out["bar_date"]).dt.tz_localize(None)
    out = out.sort_values("bar_date").reset_index(drop=True)
    # coerce close to float
    out["close"] = pd.to_numeric(out["close"], errors="coerce")
    return out


def last_close(df: pd.DataFrame) -> float:
    """Return the most recent close (float) or np.nan if unavailable."""
    out = _ensure_df(df)
    if out["close"].dropna().empty:
        return float("nan")
    return float(out["close"].iloc[-1])


def pct_change_over_period(df: pd.DataFrame, periods: int) -> float:
    """Percent change between last close and close `periods` ago.

    Returns a decimal (e.g. 0.01 == 1%). If not enough history, returns nan.
    """
    out = _ensure_df(df)
    if len(out) <= periods:
        return float("nan")
    last = out["close"].iloc[-1]
    prev = out["close"].iloc[-1 - periods]
    if pd.isna(prev) or prev == 0:
        return float("nan")
    return float(last / prev - 1.0)


def rolling_return_series(df: pd.DataFrame, window: int) -> pd.Series:
    """Percent change series over `window` periods (aligned to the last date in window)."""
    out = _ensure_df(df)
    return out["close"].pct_change(periods=window)


def rolling_volatility(df: pd.DataFrame, window: int = 20, annualize: bool = True) -> pd.Series:
    """Rolling volatility (std) of daily returns. Annualized by default.

    - window: lookback in trading days
    - returns a pd.Series aligned with input df (NaNs for early rows)
    """
    out = _ensure_df(df)
    rets = out["close"].pct_change().replace([np.inf, -np.inf], np.nan)
    # use population std (ddof=0) for realized volatility and annualize
    rv = rets.rolling(window=window).std(ddof=0)
    if annualize:
        rv = rv * sqrt(252)
    return rv


def max_drawdown(df: pd.DataFrame) -> float:
    """Maximum drawdown over the period (negative decimal, e.g. -0.2 == -20%)."""
    out = _ensure_df(df)
    close = out["close"].ffill()
    if close.dropna().empty:
        return float("nan")
    cummax = close.cummax()
    drawdown = close / cummax - 1.0
    return float(drawdown.min())


def rolling_moving_average(df: pd.DataFrame, window: int = 20) -> pd.Series:
    out = _ensure_df(df)
    return out["close"].rolling(window=window).mean()


def compute_kpis(
    df: pd.DataFrame,
    *,
    return_windows: Iterable[int] = (1, 5, 21),
    vol_window: int = 20,
    ma_window: int = 20,
    series_windows: Optional[Iterable[str]] = ("vol", "ma"),
    annualize_vol: bool = True,
) -> Dict:
    """Compute the canonical KPI set and optional series for API consumption.

    Returns a dict with keys:
      - last_close (float)
      - returns: { '1d': float, '5d': float, ... }
      - rolling_volatility: scalar (most recent) and `series` (if requested)
      - max_drawdown (float)
      - moving_average: scalar (most recent MA) and series (if requested)

    Series are returned as pandas Series (caller can serialize). For API
    convenience use `metrics_to_api_payload()` to convert to JSON-serializable
    structures.
    """
    out = _ensure_df(df)
    result: Dict = {}

    result["last_close"] = last_close(out)

    returns: Dict[str, float] = {}
    for w in return_windows:
        key = f"{w}d"
        returns[key] = pct_change_over_period(out, w)
    result["returns"] = returns

    vol_series = rolling_volatility(out, window=vol_window, annualize=annualize_vol)
    result["rolling_volatility"] = float(vol_series.iloc[-1]) if not vol_series.dropna().empty else float("nan")

    ma_series = rolling_moving_average(out, window=ma_window)
    result["moving_average"] = float(ma_series.iloc[-1]) if not ma_series.dropna().empty else float("nan")

    result["max_drawdown"] = max_drawdown(out)

    # optional series for chart overlays
    result_series: Dict[str, List[Tuple[str, float]]] = {}
    if series_windows:
        if "vol" in series_windows:
            result_series["volatility"] = [
                (d.strftime("%Y-%m-%d"), None if pd.isna(v) else float(v))
                for d, v in zip(out["bar_date"], vol_series)
            ]
        if "ma" in series_windows:
            result_series["ma"] = [
                (d.strftime("%Y-%m-%d"), None if pd.isna(v) else float(v))
                for d, v in zip(out["bar_date"], ma_series)
            ]

    result["series"] = result_series
    return result


def metrics_to_api_payload(kpis: Dict) -> Dict:
    """Convert compute_kpis() result to JSON-serializable payload (dates as ISO strings)."""
    payload = {
        "last_close": None if kpis.get("last_close") is None or pd.isna(kpis.get("last_close")) else float(kpis.get("last_close")),
        "returns": {k: (None if pd.isna(v) else float(v)) for k, v in kpis.get("returns", {}).items()},
        "rolling_volatility": (None if pd.isna(kpis.get("rolling_volatility")) else float(kpis.get("rolling_volatility"))),
        "moving_average": (None if pd.isna(kpis.get("moving_average")) else float(kpis.get("moving_average"))),
        "max_drawdown": (None if pd.isna(kpis.get("max_drawdown")) else float(kpis.get("max_drawdown"))),
        "series": kpis.get("series", {}),
    }
    return payload


__all__ = [
    "last_close",
    "pct_change_over_period",
    "rolling_return_series",
    "rolling_volatility",
    "max_drawdown",
    "rolling_moving_average",
    "compute_kpis",
    "metrics_to_api_payload",
]
