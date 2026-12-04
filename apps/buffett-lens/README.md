# Buffett Lens

A single-user study page for the [hft.md Warren Buffett pack](https://hft.md/warren-buffett). You type a ticker. The page loads multi-year figures and walks the 8-step checklist from that master prompt: circle of competence, the business, the moat, the numbers, management, price (an intrinsic-value range and a margin of safety), what can go wrong, and temperament.

The verdict is one of **worth studying**, **wait for price**, or **too hard**. The range is a no-growth band computed in the app. The quote and the band stay on the page, each in its own currency. The verdict and the margin of safety are withheld when those currencies differ, or when the share basis (share class, ADR ratio, or shares-outstanding basis) is different or unconfirmed. The page does not convert one currency into the other. Nothing here is a price target, a buy, or a sell. It is not investment advice, and it is not Warren Buffett. The letter notes are paraphrases with the year, linked to the Berkshire letter or the Owner's Manual.

Indian rupee amounts use the Indian system: one lakh is 1,00,000 and one crore is 1,00,00,000. At or above one lakh crore (10^12), the figure is written in lakh crore, so 2.5 trillion rupees is ₹2.5 lakh crore rather than 2,50,000 crore. Smaller amounts use Indian digit grouping (12,34,56,789). US dollars stay in million and billion. Both Claude and Gemini are told to keep crore and lakh when the statements are in INR.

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

`bun run dev` creates `sidecar/.venv` on first launch. **Cached AAPL** and **Cached ASIANPAINT.NS** run from `sidecar/fixtures/` with no network and no key. Asian Paints is the bundled Indian sample because Yahoo reports those statements in INR. Infosys (INFY.NS) still runs; Yahoo presents that company's statements in USD, and the page keeps that currency instead of relabeling it. A normal run tries the live source and uses the cache only when the live fetch fails and a cache exists for that ticker. With no key for the selected provider, the checklist text is the deterministic sample and the page says so.

`CHAT_PROVIDER` is `anthropic` (the default, so an existing `.env` with only `ANTHROPIC_API_KEY` behaves as before) or `gemini`. Gemini defaults to `gemini-4-carbon`, the current top-tier model on the [Gemini models page](https://ai.google.dev/gemini-api/docs/models). Set `GEMINI_CHAT_MODEL=gemini-3.8-flash` for the cheaper Flash-tier model. **Compare Claude and Gemini** runs the same computed numbers through both providers and shows the paragraphs side by side, with latency and token counts when the host returns them. The verdict and the band are computed once. If one call fails, that column shows the error and the other column stays.

Claude is asked for the checklist through a strict tool with `tool_choice` set to auto. Sonnet 5.5 rejects a forced tool choice. The default model id is `claude-sonnet-4-5`. `ANTHROPIC_MODEL` overrides it, including `claude-sonnet-5-5`. Gemini is asked through JSON mode with a response schema. Output room is 8192 tokens, and Gemini thinking is set to low so thinking tokens do not eat that room. A fenced or slightly messy reply is parsed once, then retried once. If it still fails, the page names the provider and a short reason, such as `Gemini: reply truncated (MAX_TOKENS)` or `Claude: missing step 5`, and the sidecar prints the redacted detail. A sentence that tells the reader to buy or names a price target is dropped. The rest of the checklist is kept. The computed verdict is never replaced.

Copy `.env.example` to `.env` for a live narration or an Indian broker price. The keys and the tokens are not printed or logged.

```bash
cd sidecar && .venv/bin/python -m pytest
```

To refresh the committed caches (network, no broker keys):

```bash
cd sidecar && .venv/bin/python refresh_fixtures.py
```
