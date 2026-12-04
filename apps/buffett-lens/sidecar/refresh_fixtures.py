"""Rebuild the bundled AAPL and INFY.NS caches from the live sources.

The committed JSON is what the page uses offline. Re-run this only when you
want a fresher cache. It reads no broker keys.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from fetchers import FetchError, fetch_edgar_ticker, fetch_india_statements, fetch_yahoo_price
from ratios import enrich

OUT = Path(__file__).resolve().parent / "fixtures"


def _price(ticker: str, currency: str) -> dict:
    try:
        value, found_currency = fetch_yahoo_price(ticker)
        return {
            "value": value,
            "currency": found_currency or currency,
            "provider": "yahoo",
            "provider_label": "Yahoo Finance",
            "as_of": date.today().isoformat(),
            "note": f"Cached with the sample on {date.today().isoformat()}. Not a live quote.",
        }
    except FetchError:
        return {
            "value": None,
            "currency": currency,
            "provider": "unavailable",
            "provider_label": "Unavailable",
            "as_of": None,
            "note": "No cached quote was stored with this sample.",
        }


def _write(filename: str, label: str, record: dict, price: dict) -> None:
    OUT.mkdir(exist_ok=True)
    payload = {"label": label, "fundamentals": record, "price": price}
    (OUT / filename).write_text(json.dumps(payload, indent=2) + "\n")
    years = len(record.get("years") or [])
    print(f"wrote {filename} ({years} years)")


def main() -> None:
    today = date.today().isoformat()
    apple = enrich(fetch_edgar_ticker("AAPL"))
    _write(
        "aapl.json",
        f"Cached sample pulled from SEC EDGAR companyfacts on {today}. Not a live call when the page loads this file.",
        apple,
        _price("AAPL", "USD"),
    )
    infosys = enrich(fetch_india_statements("ASIANPAINT.NS"))
    _write(
        "asianpaint_ns.json",
        f"Cached sample pulled from Yahoo Finance annual statements for ASIANPAINT.NS on {today}. Not a live call when the page loads this file.",
        infosys,
        _price("ASIANPAINT.NS", "INR"),
    )


if __name__ == "__main__":
    main()
