"""Tie a ticker to figures, a price, and the checklist."""

from __future__ import annotations

import json
import os
from pathlib import Path

from checklist import build_review, confirm_same_listing
from fetchers import fetch_edgar_ticker, fetch_india_statements, fetch_yahoo_price, http_get_json
from llm import narrate
from prices import price_for
from ratios import enrich
from symbols import TickerError, resolve_ticker

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"
FIXTURE_FILES = {
    "AAPL": "aapl.json",
    "ASIANPAINT.NS": "asianpaint_ns.json",
}


class StudyError(LookupError):
    pass


def load_fixture(ticker: str) -> dict | None:
    name = FIXTURE_FILES.get(ticker.upper())
    if name is None:
        return None
    path = FIXTURE_DIR / name
    if not path.exists():
        return None
    return json.loads(path.read_text())


def _post_json(url: str, headers: dict, payload: dict) -> dict:
    import httpx

    with httpx.Client(timeout=45) as client:
        response = client.post(url, headers=headers, json=payload)
    if response.status_code >= 400:
        raise RuntimeError(f"HTTP {response.status_code}")
    data = response.json()
    if not isinstance(data, dict):
        raise RuntimeError("model host returned an unexpected payload")
    return data


def analyze(
    ticker: str,
    market: str = "auto",
    sample: bool = False,
    env: dict | None = None,
    *,
    fetch_us=fetch_edgar_ticker,
    fetch_in=fetch_india_statements,
    yahoo=fetch_yahoo_price,
    http_get=http_get_json,
    http_post=_post_json,
) -> dict:
    settings = os.environ if env is None else env
    try:
        symbol, resolved = resolve_ticker(ticker, market)
    except TickerError as exc:
        raise StudyError(str(exc)) from exc

    fixture = load_fixture(symbol)
    origin = "live"
    origin_note = "Figures were fetched for this run."
    record = None
    if sample:
        if fixture is None:
            raise StudyError(f"No cached sample is bundled for {symbol}.")
        record = fixture["fundamentals"]
        origin = "cached-sample"
        origin_note = fixture.get("label") or "Cached sample data. Not a live fetch."
    else:
        try:
            record = fetch_us(symbol) if resolved == "US" else fetch_in(symbol)
        except Exception as exc:
            if fixture is None:
                raise StudyError(
                    f"Could not load figures for {symbol}. No cached sample is bundled for it."
                ) from exc
            record = fixture["fundamentals"]
            origin = "cached-sample"
            origin_note = (
                f"The live fetch did not succeed ({exc.__class__.__name__}). "
                "Showing the bundled cache instead. "
                + str(fixture.get("label") or "")
            ).strip()

    record = enrich(record)
    if sample:
        price = dict(fixture.get("price") or {})
        price.setdefault("currency", record.get("currency"))
        price.setdefault("provider", "yahoo")
        price.setdefault("provider_label", "Yahoo Finance")
        note = price.get("note") or "Cached with the sample. Not a live quote."
        price["note"] = note
    else:
        price = price_for(symbol, resolved, settings, yahoo, http_get)
        if price.get("value") is None and fixture and fixture.get("price", {}).get("value") is not None:
            cached = dict(fixture["price"])
            cached["note"] = (
                f"{price.get('note') or 'Live price was unavailable.'} "
                "The figure shown is the cached sample quote."
            ).strip()
            price = cached

    confirm_same_listing(record, price)
    review = build_review(record, price)
    review = narrate(review, record, settings, http_post)
    return {
        "ticker": symbol,
        "market": resolved,
        "origin": origin,
        "origin_note": origin_note,
        "fundamentals": record,
        "price": price,
        "review": review,
    }
