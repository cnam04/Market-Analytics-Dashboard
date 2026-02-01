# Metrics — definitions, formulas, examples, and API/UI guidance ✅

This document specifies the canonical KPIs used across the API and Streamlit UI. It explains how each metric is calculated, why it matters, edge-cases to watch for, example code (pandas), expected API payload shapes, and suggested acceptance tests.

---

## Summary (quick)
- **last_close** — most recent closing price
- **1d / 5d / 21d returns** — percent change over N trading days
- **rolling_volatility(window)** — rolling standard deviation of returns (annualized)
- **max_drawdown** — worst peak→trough decline in the window
- **rolling_moving_average(window)** — rolling mean of `close` (MA)

All numeric values are returned as JSON numbers (decimals for returns/vol, price for close). Time series are returned as arrays of `["YYYY-MM-DD", value|null]` pairs for easy charting.

---

## Conventions
- Input series: a time-sorted DataFrame with at least `bar_date` and `close`.
- Dates: use ISO date strings `YYYY-MM-DD` for series indices in the API.
- Returns: **decimal** (0.01 == 1%). UI may show percent-formatted strings.
- Volatility annualization (daily data): multiply by `sqrt(252)`.
- Missing / invalid data: return `null` (JSON) / `NaN` (numpy/pandas) for that value.

---

## 1) Last Close (last_close) 🟩
- What it is: the most recent closing price in the selected date range.
- Formula: `close_t`
- Pandas:

```py
last = df['close'].dropna().iloc[-1]
```

- Edge cases: return `NaN` if no valid close exists.
- API shape:

```json
{ "last_close": 412.34 }
```

- UI: large numeric headline on the KPI card with timestamp.

---

## 2) N‑day Return (1d, 5d, 21d) 📈
- What it is: percent change from the close `N` trading days ago to the most recent close.
- Formula (decimal):

```
return_N = close_t / close_{t-N} - 1
```

- Pandas:

```py
rN = df['close'].pct_change(periods=N).iloc[-1]
```

- Edge cases:
  - Require at least `N+1` valid closes.
  - If `close_{t-N}` is 0 or NaN → return `NaN`.
- Example: today=110, 5d_ago=100 → 0.10 (10%)
- API shape:

```json
{"returns": {"1d": 0.0123, "5d": 0.0345, "21d": -0.021}}
```

- UI: colored delta (+ green / - red), small sparkline.

---

## 3) Rolling Volatility (window) ⚖️
- What it is: rolling standard deviation of period-to-period returns; commonly annualized.
- Formula (realized vol, decimal):

```
vol_window = std(returns_{t-window+1..t})
annualized_vol = vol_window * sqrt(252)  # for daily data
```

- Implementation details:
  - Use population std (`ddof=0`) for realized volatility.
  - Clean returns: replace infinities, treat NaN as missing.
- Pandas:

```py
rets = df['close'].pct_change().replace([np.inf,-np.inf], np.nan)
rv = rets.rolling(window=window).std(ddof=0)
annualized = rv * np.sqrt(252)
```

- Edge cases: if fewer than `window` valid returns → `NaN`.
- API shape (scalar + optional series):

```json
{"rolling_volatility": 0.213, "series": {"volatility": [["2024-01-02", null], ["2024-01-03", 0.02]]}}
```

- UI: show as % (annualized); include lower-pane chart for the series.

---

## 4) Max Drawdown (period) ▼
- What it is: the worst peak → trough decline (as a negative decimal) over the selected range.
- Formula:

```
running_peak_t = max(close_1..close_t)
drawdown_t = close_t / running_peak_t - 1
max_drawdown = min(drawdown_t)
```

- Pandas:

```py
cummax = df['close'].cummax()
dd = df['close'] / cummax - 1.0
max_dd = dd.min()
```

- Edge cases: forward-fill small gaps for drawdown calc; if no valid closes → `NaN`.
- API:

```json
{"max_drawdown": -0.3333}
```

- UI: display as percent; annotate chart with peak and trough.

---

## 5) Rolling Moving Average (MA) — (window) ➖
- What it is: rolling mean of `close` over `window` periods (e.g., MA20).
- Formula:

```
MA_t = mean(close_{t-window+1..t})
```

- Pandas:

```py
ma = df['close'].rolling(window=window).mean()
```

- Edge cases: NaN for early rows; don't fill unless explicitly requested by UI.
- API shape (series + scalar):

```json
{"moving_average": 410.2, "series": {"ma": [["2024-01-01", null], ["2024-01-02", 409.5]]}}
```

- UI: overlay MA as a line on the price chart; allow toggling windows.

---

## API contract notes (recommended endpoint)
- Endpoint: `GET /metrics`
- Query params: `symbol`, `interval=1d`, `start`, `end`, `vol_window=20`, `ma_window=20`
- Response: `200 OK` JSON using the shape produced by `metrics_to_api_payload()` in the codebase.

Example request:
```
GET /metrics?symbol=SPY&interval=1d&start=2024-01-01&end=2024-02-01
```
Example response (abridged):
```json
{
  "last_close": 412.34,
  "returns": {"1d": 0.012, "5d": 0.034, "21d": 0.056},
  "rolling_volatility": 0.172,
  "moving_average": 408.12,
  "max_drawdown": -0.153,
  "series": { "ma": [["2024-01-01", null], ...], "volatility": [["2024-01-01", null], ...] }
}
```

---

## Acceptance criteria (suggested)
- Each KPI has at least one unit test validating correctness and common edge-cases. ✅
- `GET /metrics` returns the payload above and respects `start`/`end` bounds. ✅
- Streamlit UI displays KPIs using the payload and shows MA/vol series overlays. ✅

---

## Test cases (concrete)
- last_close: empty df -> `NaN`; single-row -> that value.
- returns: insufficient history -> `NaN`; prev==0 -> `NaN`; known values -> exact match.
- rolling_volatility: geometric series with constant pct returns -> vol ≈ 0.
- max_drawdown: explicit peak->trough sequence -> exact negative decimal.
- API: date alignment, JSON serializability, NaN -> null.

---

## UI guidance (Streamlit)
- KPI card layout: [Symbol] [Last close] [1d △] [5d △] [21d △] — colored deltas and sparklines. ✅
- Chart overlays: toggle MA20, MA50 and show volatility in a separate band. ✅
- Interactivity: date-range picker should re-run `GET /metrics` and update KPIs + overlays.

---

## Implementation notes for engineers
- Always call `analytics.db.get_price_bars_df()` to get canonical input for metrics.
- Keep metric functions pure and fast (operate on in-memory DataFrame). Unit-test each function.
- The API should return raw numeric values and let the UI format (rounding, percent signs).

---

## Appendix — quick pandas snippets
- Rolling 20-day volatility (annualized):

```py
rets = df['close'].pct_change().replace([np.inf, -np.inf], np.nan)
vol20 = rets.rolling(window=20).std(ddof=0) * np.sqrt(252)
```

- Max drawdown:

```py
cummax = df['close'].cummax()
max_dd = (df['close'] / cummax - 1.0).min()
```

---

If you want, I can now:
- (A) implement the `GET /metrics` Flask endpoint (with OpenAPI spec & tests), or
- (B) wire the Streamlit KPI cards to call the API and render overlays.

Which should I do next? 🔧