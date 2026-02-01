import sys
from pathlib import Path
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


from analytics import metrics as M


def make_linear_series(n=30, start=100.0, step=1.0):
    dates = pd.date_range("2024-01-01", periods=n, freq="D")
    closes = [start + i * step for i in range(n)]
    return pd.DataFrame({"bar_date": dates, "close": closes})


def test_last_close_and_returns():
    df = make_linear_series(n=10, start=100.0, step=2.0)
    assert M.last_close(df) == 100.0 + 2.0 * 9
    # 1d return = (last / prev) - 1 == (118 / 116) - 1
    assert M.pct_change_over_period(df, 1) == pytest.approx((118.0 / 116.0) - 1.0)
    # 5d return
    assert M.pct_change_over_period(df, 5) == pytest.approx((118.0 / 108.0) - 1.0)


def test_rolling_volatility_and_ma():
    # geometric series with constant percent returns -> rolling vol should be ~0
    def make_geom_series(n=30, start=10.0, rate=0.01):
        dates = pd.date_range("2024-01-01", periods=n, freq="D")
        closes = [start * ((1.0 + rate) ** i) for i in range(n)]
        return pd.DataFrame({"bar_date": dates, "close": closes})

    g = make_geom_series(n=30, start=10.0, rate=0.01)
    vol = M.rolling_volatility(g, window=3, annualize=False)
    assert vol.dropna().max() == pytest.approx(0.0, abs=1e-12)

    # linear series is fine for MA check — compute expected from the input to avoid hard-coded offsets
    df = make_linear_series(n=30, start=10.0, step=1.0)
    ma = M.rolling_moving_average(df, window=3)
    expected_ma = df["close"].iloc[-3:].mean()
    assert ma.iloc[-1] == pytest.approx(expected_ma)


def test_max_drawdown():
    df = pd.DataFrame(
        {
            "bar_date": ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"],
            "close": [100.0, 120.0, 80.0, 90.0],
        }
    )
    assert M.max_drawdown(df) == pytest.approx((80.0 / 120.0) - 1.0)


def test_compute_kpis_payload_serializable():
    df = make_linear_series(n=30, start=50.0, step=2.0)
    k = M.compute_kpis(df, return_windows=(1, 5, 21), vol_window=5, ma_window=3)
    payload = M.metrics_to_api_payload(k)
    assert isinstance(payload["last_close"], float)
    assert "1d" in payload["returns"]
    assert isinstance(payload["series"], dict)
