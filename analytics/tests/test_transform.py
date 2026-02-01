import sys
from pathlib import Path
import pandas as pd

# Ensure project root is on sys.path so `import analytics` works in all pytest collection modes
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analytics import transform as T


def sample_df():
    return pd.DataFrame(
        {
            "bar_date": ["2024-01-01", "2024-01-02"],
            "open": [100.0, 101.0],
            "high": [101.0, 102.0],
            "low": [99.0, 100.0],
            "close": [100.5, 101.5],
            "volume": [1_000, 2_000],
        }
    )


def test_clean_price_bars_defaults_to_db_columns():
    df = sample_df().drop(columns=["adj_close"], errors="ignore")
    cleaned = T.clean_price_bars(df, require_non_empty=True)

    # default behavior should enforce DB column set/order
    assert list(cleaned.columns) == list(T._DB_COL_ORDER)
    # adj_close should have been filled from close
    assert cleaned["adj_close"].iloc[0] == cleaned["close"].iloc[0]


def test_clean_price_bars_adj_close_fallback():
    df = sample_df().drop(columns=["adj_close"], errors="ignore")
    cleaned = T.clean_price_bars(df)
    assert "adj_close" in cleaned.columns
    assert cleaned["adj_close"].iloc[0] == 100.5


def test_transform_and_prepare_returns_rows():
    df = sample_df()
    cleaned, rows = T.transform_and_prepare(df, require_non_empty=True)

    assert isinstance(cleaned, pd.DataFrame)
    assert isinstance(rows, list)
    assert len(rows) == cleaned.shape[0]

    example = rows[0]
    # keys match DB column order and types are JSON/DB-serializable
    assert list(example.keys()) == [c for c in T._DB_COL_ORDER if c in cleaned.columns]
    assert isinstance(example["bar_date"], str)
    assert isinstance(example["close"], float)
    assert isinstance(example["volume"], int)
