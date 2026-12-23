# NSE Constant Rebalanced Portfolio

A client-side calculator for Thomas Cover’s constant-rebalanced / volatility-pumping idea on a bundled 15-year NSE snapshot (Jan 2011–Dec 2026). Pick a pair or build a 2–6 asset book, change the rebalance rule, NSE cost, and Indian STCG/LTCG tax drag, and watch the equity and weight-drift charts update in the browser.

Research demo only. **Not investment advice.**

## Sources

- Snapshot: `data/source/prices_clean.csv` (adjusted daily prices) and `data/source/universe.json`
- Reference simulator: `data/source/run_backtests.py` (`simulate_portfolio`, `simulate_universal`, `calc_metrics`, RF = 6%, NSE cost = 0.25%/side)
- Cover, T. M. (1991). Universal portfolios. *Mathematical Finance*.

The CSV has 66 NSE stocks plus `GOLDBEES.NS` and `^NSEI`. `universe.json` also lists `VEDL.NS` and `TATAMOTORS.NS`, which have no prices in this snapshot.

## Run

Requires [Bun](https://bun.sh).

```bash
cd apps/nse-rebalance
bun install
bun run dev
```

Open http://127.0.0.1:5178/

```bash
bun test
bun scripts/compact-prices.ts   # rebuild public/data from the source CSV
```

No backend and no API keys. The compact snapshot is `public/data/prices.f64` (Float64, full precision) plus `prices-meta.json`. Gzipped size is about 1.1 MB.

## What it shows

- Presets: BEL + Divi’s, Navin Fluorine + Persistent, NALCO + Prestige, BEL + Gold BeES
- Rules: buy & hold, daily/weekly/monthly/quarterly/annual, ± drift band, inverse-vol, and 2-asset Cover Universal Portfolio
- Tax toggle: FIFO lots, 20% STCG (&lt; 365 days), 12.5% LTCG (≥ 365 days) above ₹1.25 lakh per Indian FY, with intra-FY loss offset
- “What to Trade Today”: hold if inside the band, otherwise exact ₹ buy/sell orders and estimated NSE cost

Parity tests compare rounded metrics to the reference `results.json` for the three blue-chip pairs.

## Limits

- Static historical snapshot, not live NSE data
- Tax-on equity is share-based; tax-off metrics match the reference weight simulator
- GOLDBEES is taxed with the same listed-equity STCG/LTCG rules and labeled as such
- Universal Portfolio is implemented for exactly two assets
- No surcharge, cess, or broker-specific contract notes
