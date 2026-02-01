# Curated instruments — reference

Purpose: concise catalog of symbols used by the dashboard.
---

## Quick reference table
| Symbol | Name (ticker) | Category | Primary use | Notes / why include |
|---|---|---|---|---|
| `SPY` | S&P 500 ETF | Benchmark (equity) | Market baseline / risk-on vs risk-off | Use to separate market-driven moves from sector/commodity-specific moves |
| `XLE` | Energy Select Sector SPDR | Sector (equity) | Energy-equity behavior | Compare company-level reactions vs commodity prices |
| `USO` | United States Oil Fund | Commodity (oil proxy) | Oil price dynamics, volatility, drawdown analysis | Futures-based ETF — watch roll/contango effects |
| `UNG` | United States Natural Gas Fund | Commodity (gas proxy) | Natural gas trends / cross-commodity comparisons | High idiosyncratic volatility vs oil |
| `DBC` | Invesco DB Commodity Index | Broad commodities | Macro commodity regime signal | Tells if moves are commodity-wide or energy-specific |
| `GLD` | SPDR Gold Shares | Commodity / store-of-value | Safe-haven / commodity regime context | Useful for stress/regime analysis |
| `UUP` | Invesco DB US Dollar Index Bullish Fund | Macro (USD) | Dollar strength / macro driver | Dollar inversely related to many commodity prices |
| `IEF` | iShares 7–10y Treasury ETF | Rates / risk regime | Interest-rate context / flight-to-quality | Useful when interpreting rate-driven moves in equities/commodities |

---

## Usage & presets
- "Energy snapshot" preset: `['USO','UNG','XLE','SPY']` — quick view of commodity vs equity behavior.  
- "Macro + commodities" preset: `['SPY','DBC','GLD','UUP','IEF']` — see commodity regime + macro drivers.
---

## Detailed descriptions (original notes)

These are the original long-form descriptions and rationale (preserved verbatim for reference):

1) SPY — S&P 500 ETF (broad US equity market)

Description: Basket of large U.S. stocks; commonly used “market benchmark.”

Why useful: Baseline to judge whether a move is market-wide (risk-on/risk-off) vs specific to energy/commodities.

2) XLE — Energy Select Sector SPDR (energy equities)

Description: Basket of major U.S. energy companies (integrated oil, services, etc.).

Why useful: Separates energy company stock behavior from the underlying commodity; helps compare “commodity move” vs “equity sector move.”

3) USO — United States Oil Fund (oil proxy)

Description: ETF designed to track crude oil exposure (typically via futures).

Why useful: Simple proxy for oil price dynamics; key instrument to analyze trends, volatility, and drawdowns in oil-linked exposure.

4) UNG — United States Natural Gas Fund (natural gas proxy)

Description: ETF designed to track natural gas exposure (typically via futures).

Why useful: Adds a second major energy commodity with different behavior; enables oil vs gas comparisons and cross-correlation.

5) DBC — Invesco DB Commodity Index Tracking Fund (broad commodities basket)

Description: Basket representing diversified commodity exposure across multiple commodities.

Why useful: Helps answer “is this commodities overall moving, or just energy?” — provides broader commodity context.

6) UUP — Invesco DB US Dollar Index Bullish Fund (USD proxy)

Description: Proxy for U.S. dollar strength versus a basket of major currencies.

Why useful: Macro context: dollar strength often relates to commodity pricing dynamics; supports “macro driver” overlays and correlation checks.

7) IEF — iShares 7–10 Year Treasury Bond ETF (rates proxy)

Description: Basket of intermediate-term U.S. Treasury bonds; commonly used rates/flight-to-safety proxy.

Why useful: Adds interest-rate / risk-regime context; helps interpret whether moves coincide with broader shifts in rates and risk appetite.

8) GLD — SPDR Gold Shares (gold proxy)

Description: ETF proxy for gold exposure (commodity / store-of-value).

Why useful: Adds a “commodity that behaves differently” in many regimes; useful for stress/regime context and commodity cross-comparisons.

---

## CSV (copy → paste into seed script or spreadsheet)
Symbol,Name,Category,Notes
SPY,S&P 500 ETF,Benchmark,Market baseline
XLE,Energy Select Sector SPDR,Sector,Energy-equity behavior
USO,United States Oil Fund,Commodity (oil proxy),Futures-based — watch roll effects
UNG,United States Natural Gas Fund,Commodity (gas proxy),High idiosyncratic volatility
DBC,Invesco DB Commodity Index,Broad commodities,Commodity-basket context
GLD,SPDR Gold Shares,Commodity,Safe-haven / regime context
UUP,Invesco DB US Dollar Index Bullish Fund,Macro (USD),Dollar / commodity driver
IEF,iShares 7-10y Treasury ETF,Rates,Interest-rate / risk-regime context

---

## Implementation notes (seed / validation)
- Seed `instruments` table with `symbol`, `name`, `asset_class` and `is_active` fields.  
- Validate symbol input in the API against this curated list to avoid typos and unsupported tickers.  
