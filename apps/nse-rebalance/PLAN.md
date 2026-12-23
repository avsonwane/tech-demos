# NSE Constant Rebalanced Portfolio

## Goal

A single-user, pure client-side calculator that replays Thomas Cover’s constant-rebalanced / volatility-pumping idea on a bundled 15-year NSE snapshot, and shows how rebalance rules, NSE costs, and Indian STCG/LTCG tax change the path versus buy-and-hold and Nifty 50.

## Single-user MVP

- One page. Presets for BEL.NS + DIVISLAB.NS, NAVINFLUOR.NS + PERSISTENT.NS, NATIONALUM.NS + PRESTIGE.NS, and BEL.NS + GOLDBEES.NS. A searchable, sector-filtered picker covers every ticker in the bundled snapshot (the CSV has 66 NSE names plus GOLDBEES.NS and ^NSEI; `universe.json` also lists VEDL.NS and TATAMOTORS.NS, which have no prices). Portfolios hold 2–6 assets with editable target weights and starting capital in INR (default ₹1,00,000).
- Date range: 3Y, 5Y, 10Y, 15Y, or custom start/end, sliced the same way as the reference script (`loc[start:end]`, forward-fill, drop remaining NaNs).
- Rebalance rules: Buy & Hold, Daily, Weekly, Monthly, Quarterly, Annual, Drift Band (±% slider, default ±10%), Inverse-Vol Monthly, Inverse-Vol Band, and 2-asset Cover Universal Portfolio.
- NSE cost per side slider (default 0.25%, range 0–1%) and risk-free rate (default 6%).
- Toggleable Indian equity tax drag: FIFO lots, 20% STCG if held &lt; 365 days, 12.5% LTCG if held ≥ 365 days, ₹1.25 lakh LTCG exemption per Indian FY (1 Apr–31 Mar), realized losses offset gains in the same FY. Assumptions live in a tooltip/footnote.
- Charts: equity (linear/log) for the selected strategy vs buy-and-hold, daily rebalance, each leg, and ^NSEI, with markers on rebalance dates; weight-drift chart with the ±band corridor.
- Metrics table, expandable rebalance trade log with CSV export, and a “What to Trade Today” calculator (shares or ₹ holdings, target weights, drift band → hold or exact ₹ orders plus estimated NSE cost).
- INR formatting in lakhs and crores everywhere (`₹1.25 lakh`, `₹2.40 crore`, `₹2.5 lakh crore` at ≥ 10^12; Indian digit grouping below 1 lakh).
- `simulate_portfolio`, `simulate_universal`, and `calc_metrics` ported to TypeScript with numerical parity against `run_backtests.py` / `results.json` when tax is off.
- Research demo only. The page says this is not investment advice. No broker, no live quotes, no accounts.

## Out of scope

Live NSE data, order routing, multi-user saves, walk-forward pair discovery UI, Cover Universal Portfolio for more than two assets, surcharge/cess on tax, debt/gold-ETF tax schedules distinct from listed equity (GOLDBEES is modeled with the same listed-equity STCG/LTCG rules and labeled as such), and dividend cashflows beyond what adjusted prices already embed.

## Vertical slices

1. Scaffold Vite + React + TypeScript, write `bunfig.toml`, init shadcn Sera, pin the dev server to port 5178.
2. Compact the price CSV into a columnar Float64 snapshot plus `universe.json`, with a reproducible compaction script. Keep full IEEE precision so parity tests can match the Python simulator (2-decimal rounding would break `results.json`).
3. Port the three reference functions to TypeScript. `bun test` checks BEL+DIVISLAB, NAVINFLUOR+PERSISTENT, and NATIONALUM+PRESTIGE for buy-and-hold, daily, and ±10% band at 0% and 0.25%/side.
4. Add the tax-lot engine, INR formatter, and trade-today calculator, each with unit tests.
5. Wire the page: presets, controls, charts, metrics, trade log, tax toggle, and the calculator. Recalculate in the browser on every control change.

## Stack

- **Vite + React + TypeScript** via `bunx create-vite --template react-ts --no-immediate`. One interactive page; a backend would violate the no-API-keys, client-only constraint.
- **shadcn/ui preset Sera** (`--preset sera --base radix`). Sera is the minimalist editorial preset already used by the other demos. Components added as needed: button, card, input, label, select, badge, slider, switch, tabs, tooltip, separator, table.
- **TradingView Lightweight Charts** (Apache-2.0). Fifteen years of daily points (~3,900) with several overlay series and rebalance markers; canvas stays interactive when sliders move. Weight drift uses the same library.
- **Static columnar snapshot.** Dates + ticker metadata in JSON; prices as little-endian Float64 (NaN for missing). Gzipped size is about 1 MB and keeps the exact floats the parity tests need.
- **`bunfig.toml`** with `[install] minimumReleaseAge = 259200`, written before `bun install`.
- **`bun test`** for simulator parity, tax lots, INR formatting, and the trade-today calculator. No git hooks: the repo has no hook runner.

## Layout

```
apps/nse-rebalance/
  PLAN.md
  README.md
  bunfig.toml
  scripts/compact-prices.ts
  public/data/          compact snapshot + universe.json
  src/engine/           simulate, metrics, tax lots, format, trade-today
  src/features/rebalance/
  src/components/ui/
  tests/
```

## Tax and cost assumptions (also shown in the UI)

- Parity mode (tax off) matches the reference weight simulator: cost is `value *= (1 - 2 * one_way_turnover * cost_per_side)` and no rebalance is taken on the last bar.
- Tax-on mode tracks shares and FIFO lots. Each rebalance sell realizes STCG or LTCG from lot dates. Transaction costs are deductible in the gain calculation. Tax is paid from portfolio cash on the rebalance date and reduces subsequent equity.
- STCG 20% has no annual exemption. LTCG 12.5% applies only to net LTCG above ₹1.25 lakh in the FY. Net STCL offsets STCG first, then LTCG; net LTCL offsets LTCG only. Unused exemption does not carry forward. No surcharge, cess, or grandfathering.
- Buy-and-hold realizes no tax until a sale; the demo does not force a terminal liquidation unless the user turns on an explicit “tax if sold on the last day” note in the footnote (default: tax only on modeled sells).
- “What to Trade Today” uses the same cost-per-side and band rule as the backtest, without tax, unless the tax toggle is on and lot inputs are provided. Default calculator path is cost-only.

## Testing

Parity tests load the compact snapshot, rebuild each pair’s price window the way `run_backtests.py` does, and compare rounded `calc_metrics` fields to `results.json` for 15Y/10Y/5Y/3Y where those keys exist. Tax tests cover &lt;365 vs ≥365 day lots, the 1 April exemption reset, and intra-FY loss offset. Formatter tests cover lakh/crore/lakh-crore and Indian grouping. Trade-today tests cover in-band hold and breached buy/sell notionals.

## Deferred

- Distinct tax treatment for GOLDBEES (currently labeled as modeled like listed equity).
- Universal Portfolio on a 2-simplex grid for 3+ assets.
- Inflation-adjusted equity and rolling-window win-rate charts from the reference script.
- Importing a live broker holdings CSV.
