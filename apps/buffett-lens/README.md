# Buffett Lens

A single-user study page for the [hft.md Warren Buffett pack](https://hft.md/warren-buffett). You type a ticker. The page loads multi-year figures and walks the 8-step checklist from that master prompt: circle of competence, the business, the moat, the numbers, management, price (an intrinsic-value range and a margin of safety), what can go wrong, and temperament.

The verdict is one of **worth studying**, **wait for price**, or **too hard**. The range is a no-growth band computed in the app. The quote and the band stay on the page, each in its own currency. The verdict and the margin of safety are withheld when those currencies differ, or when the share basis (share class, ADR ratio, or shares-outstanding basis) is different or unconfirmed. The page does not convert one currency into the other. Nothing here is a price target, a buy, or a sell. It is not investment advice, and it is not Warren Buffett. The letter notes are paraphrases with the year, linked to the Berkshire letter or the Owner's Manual.

Bookmark this demo came from: https://x.com/RitOnchain/status/2128140179294818775

## Markets

- **US.** Annual 10-K figures from the SEC EDGAR `companyfacts` API. No key. Requests send a descriptive `User-Agent`.
- **India.** Annual statements from Yahoo Finance via `yfinance` for `.NS` and `.BO` tickers, in the currency Yahoo reports, usually a March year-end. Yahoo is unofficial and delayed, its terms restrict automated collection, and some lines are missing. This is a local study page. Each number is badged with its source, and gaps are listed.

There is no free Indian equivalent of EDGAR. BSE and NSE XBRL filings, and an uploaded annual report, would be closer to the primary document. They are not wired up. See `PLAN.md`.

The current price is separate. US prices come from Yahoo. Indian prices come from Yahoo unless `INDIA_PRICE_PROVIDER` is `fyers`, `kite`, or `breeze` and that provider's variables are set. A missing token, a BSE name under Breeze, or any error falls back to Yahoo. The page names the provider that supplied the price.

Kite Connect and Breeze do not publish financial statements (quotes, candles, and orders). Fyers quotes are the same. Fyers also has a screeners call that can return a handful of fundamental columns for a filtered list, which is not a multi-year statement and is not used here.

**Kite and Fyers access tokens expire daily.** The Breeze session token expires too. Refresh them in `.env`. Do not commit that file.

## Run

From this directory, with [Bun](https://bun.sh) and [uv](https://docs.astral.sh/uv/):

```bash
bun install
bun run dev
```

The page is http://127.0.0.1:5175. The API is http://127.0.0.1:8011. Vite proxies `/api`. Set `VITE_PORT` and `LENS_PORT` in `.env` if those ports are taken.

`bun run dev` creates `sidecar/.venv` on first launch. **Cached AAPL** and **Cached ASIANPAINT.NS** run from `sidecar/fixtures/` with no network and no key. Asian Paints is the bundled Indian sample because Yahoo reports those statements in INR. Infosys (INFY.NS) still runs; Yahoo presents that company's statements in USD, and the page keeps that currency instead of relabeling it. A normal run tries the live source and uses the cache only when the live fetch fails and a cache exists for that ticker. With no `ANTHROPIC_API_KEY`, the checklist text is the deterministic sample and the page says so.

Copy `.env.example` to `.env` for a live Claude narration or an Indian broker price. The key and the tokens are not printed or logged.

```bash
cd sidecar && .venv/bin/python -m pytest
```

To refresh the committed caches (network, no broker keys):

```bash
cd sidecar && .venv/bin/python refresh_fixtures.py
```
