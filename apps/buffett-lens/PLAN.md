# Buffett Lens

## Goal

A single-user study page: type a US or Indian ticker, read multi-year fundamentals, and walk Warren Buffett’s 8-step checklist, ending with what we know, what we don’t, a verdict, an intrinsic-value range, and a margin-of-safety note.

## Single-user MVP

- One page. Ticker box accepts `AAPL`, `RELIANCE.NS`, `TCS.BO`. A market control (Auto / US / India) appends `.NS` when India is selected and the symbol has no suffix. `.NS` and `.BO` always mean India.
- The page loads a normalized record: several years of revenue, operating and net margins, ROE, ROIC, debt, cash, free cash flow, share count, and owner earnings. Every figure carries a source. Missing inputs stay missing and are listed as gaps.
- US statements come from the SEC EDGAR `companyfacts` XBRL API (no key). The request sends a descriptive `User-Agent`. Annual figures are `10-K` / `10-K/A` facts with `fp == FY`, one row per period-end date, latest filing wins. The `fy` field is the filing's fiscal year, so comparative columns in one 10-K share it; the column year is the year of `end`. A flow fact is kept only when its span is about a year.
- India statements come from Yahoo Finance through `yfinance` (`.NS` / `.BO`). There is no free EDGAR equivalent. Currency is INR. The usual fiscal year ends in March; the year label is the period-end date. Yahoo is unofficial and delayed, line items differ by company, and ROIC and owner earnings are computed here, not copied from a vendor field.
- Current price is separate from the statements. US prices come from Yahoo. Indian prices come from Yahoo unless `INDIA_PRICE_PROVIDER` is `fyers`, `kite`, or `breeze` and that provider’s variables are set. A missing key, a `.BO` name when Breeze is selected (Breeze’s docs cover NSE, not BSE), or any provider error falls back to the Yahoo price. The page names the provider that supplied the price.
- The checklist follows the [hft.md Warren Buffett master prompt](https://hft.md/warren-buffett), in order: circle of competence, the business, the moat, the numbers, management, price (intrinsic-value range and margin of safety), what can go wrong, temperament. Verdict is one of `worth studying`, `wait for price`, `too hard`.
- The value range is a no-growth band on average owner earnings per share. It is computed in this app. A model may write the prose; it does not replace the figures, the range, or the verdict. There is no price target and no buy or sell.
- Letter notes are paraphrases with year and a link to the Berkshire letter or the Owner’s Manual. They are not quotations.
- `ANTHROPIC_API_KEY` in `.env` sends the figures to Claude for the step prose. With no key, or if the call fails, the same page shows the deterministic write-up and says so.
- Bundled caches for `AAPL` and `ASIANPAINT.NS` run with no network and no key. Asian Paints is the Indian cache because Yahoo reports it in INR. Infosys (`INFY.NS`) is accepted, and Yahoo's statement currency for that name is USD, which the page keeps and labels. The page labels caches as cached sample data. **Cached sample** forces that path. A normal run tries the live source and uses the cache only if the live fetch fails and a cache exists.
- A line on the page says this is not investment advice.

## Out of scope

Accounts, portfolios, orders, brokers’ order APIs, price targets, buy/sell buttons, alerts, and saving runs. No second app. No edits outside `apps/buffett-lens/` except one bookmark entry.

## Vertical slices

1. Pure normalizers: an EDGAR `companyfacts` fragment and a Yahoo statement dict become one schema, with gaps left empty. Pytest covers both and the checklist shape.
2. Sidecar: sample caches, live EDGAR and Yahoo fetches, optional Indian price providers behind mocks, Claude when a key exists.
3. The page: ticker, market control, badges, table, eight steps, verdict, range, margin note, disclaimer.

## Stack

- **Vite + React + TypeScript** via `bunx create-vite --template react-ts --no-immediate`. One screen. Next.js would add a second server beside the Python sidecar.
- **shadcn/ui preset Sera** (`--preset sera --base radix`). Sera is the minimalist editorial preset already used by the other demos. Components added as needed: button, card, input, label, badge, separator.
- **FastAPI + uvicorn** on `127.0.0.1:8011`. Vite on `5175` proxies `/api`. Those ports are free of the other demos (`5173`/`8000` and `5174`/`8010`).
- **httpx** for EDGAR, Claude, and the broker quote calls. No broker SDK is installed, so an unused provider cannot break `bun run dev`.
- **yfinance** for Indian annual statements and for the Yahoo price.
- **uv + Python 3.13** and `sidecar/requirements.txt`. `bun run dev` creates `sidecar/.venv` when imports are missing.
- **`bunfig.toml`** with `[install] minimumReleaseAge = 259200`, written before `bun install`.

## India data choice

Yahoo Finance via `yfinance` is the statement source. It needs no key, it already speaks `.NS` and `.BO`, and it returns annual income, balance sheet, and cash flow. The tradeoff is that Yahoo is not the exchange and not the annual report. Yahoo's terms restrict automated collection, so this is a local study page for a few tickers, not a data product. A blocked or empty table is a failed fetch, and the page says so.

Not used for statements:

- **BSE and NSE XBRL filings.** They are the primary documents, and they are free to read, but each filer uses its own taxonomy. Parsing that well is a filing project, not this page. Deferred.
- **Annual-report upload.** The right way to fill a gap the API does not have. Deferred.
- **Screener.in HTML.** Useful ratios, but it is a scrape of a page that expects a browser, and it is not a statement API. Deferred.

## Broker price providers

`INDIA_PRICE_PROVIDER` may be empty, `yahoo`, `fyers`, `kite`, or `breeze`.

| Provider | Quote call | Credentials in `.env` |
| --- | --- | --- |
| Fyers | `GET https://api-t1.fyers.in/data/quotes` | `FYERS_APP_ID`, `FYERS_ACCESS_TOKEN` |
| Zerodha Kite Connect | `GET https://api.kite.trade/quote` | `KITE_API_KEY`, `KITE_ACCESS_TOKEN` |
| ICICI Breeze | `GET https://api.icicidirect.com/breezeapi/api/v1/quotes` | `BREEZE_API_KEY`, `BREEZE_API_SECRET`, `BREEZE_SESSION_TOKEN`, `BREEZE_USER_ID` |

Kite Connect and Breeze do not expose financial statements. Kite’s published surface is quotes, OHLC, and orders; Kite staff have said there is no fundamentals API. Breeze `get_quotes` returns the last price and related quote fields, and `historicalcharts` returns candles. Breeze stock codes are not always the NSE symbol (the docs use `RELIND` for Reliance). Set `BREEZE_STOCK_CODES=RELIANCE:RELIND` when you know the code. Breeze’s reference, as checked for this plan, covers NSE and not BSE, so a `.BO` ticker does not call Breeze.

Fyers’ quotes API is last price, depth, and candles, not statements. A later screeners endpoint can return up to ten fundamental columns (including some P&L, balance-sheet, and cash-flow fields) for a filtered list of names. That is not a multi-year statement for one company, it still needs an app id and a daily token, and this app does not use it for the checklist numbers.

Kite and Fyers access tokens expire daily. The Breeze session token expires as well (the login redirect issues a fresh `API_Session`). The README says so. None of these values are printed, logged, or committed. Tests mock the HTTP calls.

## Checklist math (deterministic)

Owner earnings follow the 1986 letter as far as the statements allow: net income + depreciation − a maintenance-capex proxy. The proxy is the lesser of depreciation and total capital spending, and it is labeled as a proxy because the filing does not split maintenance from growth. If depreciation or capital spending is missing, owner earnings is a gap, not a zero.

The range is the average of up to three years of owner earnings per share, times a multiple band (8–12×, 10–15×, or 12–18×) chosen from the level and steadiness of return on equity and operating margin. The band is a no-growth shorthand (a multiple is `1 / capitalization rate`). It assumes owner earnings stay flat. It is not a target.

Margin of safety compares the price with the **low** end of that band only when the quote and the band are in the same currency and on the same confirmed share basis (one listed share of that ticker). A different currency, a different share class or ADR ratio, or an unconfirmed basis withholds the price verdict and the margin. Both numbers stay visible, each labelled. There is no silent FX conversion. At least 25% under that low end, and the record is not in the too-hard pile, is `worth studying`. A price above that cushion is `wait for price`. Too short a record, no owner earnings, non-positive latest owner earnings, debt above three times equity, or revenue down more than 30% from an earlier year in the window is `too hard`. A missing price does not invent one; the business can still be `worth studying` while the margin stays unknown.

ROE uses average equity when the prior year exists, otherwise ending equity, and says which. ROIC uses operating income × (1 − tax rate) ÷ (equity + debt − cash). The tax rate is tax ÷ pretax when that ratio sits between 0 and 50 percent; otherwise 21% (US) or 25% (India), labeled as a statutory stand-in.

## Layout

```
apps/buffett-lens/
  src/features/lens/     page, formatters, API client
  src/components/ui/     shadcn components actually used
  scripts/dev.ts         sidecar + Vite
  sidecar/app.py         FastAPI
  sidecar/edgar.py       companyfacts → schema
  sidecar/india.py       Yahoo statements → schema
  sidecar/ratios.py      margins, ROE, ROIC, FCF, owner earnings
  sidecar/checklist.py   eight steps, verdict, range
  sidecar/prices.py      Yahoo default; Fyers, Kite, Breeze optional
  sidecar/letters.py     paraphrases with years
  sidecar/fixtures/      cached AAPL and ASIANPAINT.NS
  sidecar/tests/
```

## Testing and hooks

Pytest covers EDGAR normalization, India normalization, the checklist output shape and the three verdicts, and price-provider selection with mocked HTTP (including fallback and redaction). No test calls an LLM, EDGAR, Yahoo, or a broker. No git hooks: the repo has no hook runner.

## Compare Claude and Gemini

`CHAT_PROVIDER` selects who writes the checklist paragraphs. The default is Anthropic, so a setup that only has `ANTHROPIC_API_KEY` does not change. Gemini is optional (`GEMINI_API_KEY`, `GEMINI_CHAT_MODEL`). The default Gemini model is `gemini-4-carbon`, the current top tier on the Gemini models page. `gemini-3.8-flash` is the cheaper Flash-tier option documented there. Compare runs both calls in parallel on one computed study. The verdict, the owner-earnings band, and the currency/share-basis check are copied onto both sides. Only the paragraphs can differ. A failed call is shown as that side's error.

INR display uses lakh and crore, including lakh crore at 10^12 (₹2.5 lakh crore, not 2,50,000 crore). USD stays on million and billion. The model prompt says the same when the statements are in INR.

## Deferred

- Discounted-cash cases with a growth rate the user types. The band stays no-growth so the app does not smuggle a forecast into a target.
- Parsing BSE/NSE XBRL or an uploaded annual report.
- Using the Fyers screener field list as a statement source.
- A Breeze symbol master. Unknown codes fall back to Yahoo.
- Reading management candor from the letter to shareholders. The filings extract has no prose, so candor stays in “what we don’t know.”
- Token-by-token streaming of the model reply.
- A dollar estimate of the model call. The page shows tokens and latency only.
