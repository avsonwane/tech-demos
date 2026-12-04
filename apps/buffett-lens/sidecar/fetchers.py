"""Live fetches. Tests do not import this module's network path."""

from __future__ import annotations

import math
from datetime import datetime

import httpx

from edgar import normalize_edgar
from india import normalize_india

SEC_USER_AGENT = "buffett-lens local study demo (educational; buffett-lens@example.com)"
SEC_TICKERS = "https://www.sec.gov/files/company_tickers.json"
SEC_FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"


class FetchError(RuntimeError):
    pass


def http_get_json(url: str, headers: dict, body: str | None = None) -> dict:
    request_headers = {"User-Agent": SEC_USER_AGENT, "Accept": "application/json"}
    request_headers.update(headers)
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        response = client.request("GET", url, headers=request_headers, content=body)
    if response.status_code >= 400:
        raise FetchError(f"HTTP {response.status_code} from a data host")
    try:
        payload = response.json()
    except ValueError as exc:
        raise FetchError("Data host did not return JSON") from exc
    if not isinstance(payload, dict):
        raise FetchError("Data host returned an unexpected payload")
    return payload


def fetch_edgar_ticker(ticker: str, http_get=http_get_json) -> dict:
    headers = {"User-Agent": SEC_USER_AGENT, "Accept": "application/json"}
    catalog = http_get(SEC_TICKERS, headers)
    rows = catalog.values() if isinstance(catalog, dict) else catalog
    match = None
    for row in rows:
        if isinstance(row, dict) and str(row.get("ticker", "")).upper() == ticker.upper():
            match = row
            break
    if match is None:
        raise FetchError(f"No SEC company tickers row for {ticker}")
    try:
        cik = int(match["cik_str"])
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(f"SEC ticker row for {ticker} has no CIK") from exc
    facts = http_get(SEC_FACTS.format(cik=cik), headers)
    name = match.get("title") or facts.get("entityName") or ticker
    return normalize_edgar(facts, ticker, name)


def _cell(value) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def frame_to_dict(frame) -> dict:
    if frame is None:
        return {}
    empty = getattr(frame, "empty", False)
    if empty:
        return {}
    output: dict[str, dict] = {}
    try:
        columns = list(frame.columns)
        index = list(frame.index)
    except AttributeError:
        return {}
    for row_name in index:
        series: dict[str, float] = {}
        for column in columns:
            number = _cell(frame.at[row_name, column])
            if number is None:
                continue
            if isinstance(column, datetime):
                key = column.date().isoformat()
            else:
                key = str(column)[:10]
            series[key] = number
        if series:
            output[str(row_name)] = series
    return output


def fetch_india_statements(ticker: str) -> dict:
    import yfinance as yf

    instrument = yf.Ticker(ticker)
    statements = {
        "income": frame_to_dict(getattr(instrument, "financials", None)),
        "balance": frame_to_dict(getattr(instrument, "balance_sheet", None)),
        "cashflow": frame_to_dict(getattr(instrument, "cashflow", None)),
    }
    info = {}
    try:
        raw = instrument.info
        if isinstance(raw, dict):
            info = raw
    except Exception:
        info = {}
    name = info.get("shortName") or info.get("longName") or ticker
    currency = info.get("financialCurrency") or "INR"
    record = normalize_india(statements, ticker, name, currency)
    if not record["years"]:
        raise FetchError(f"Yahoo Finance returned no annual statements for {ticker}")
    return record


def fetch_yahoo_price(ticker: str) -> tuple[float, str]:
    import yfinance as yf

    instrument = yf.Ticker(ticker)
    fast = getattr(instrument, "fast_info", None)
    price = None
    currency = None
    if fast is not None:
        for key in ("last_price", "lastPrice"):
            try:
                candidate = fast[key]
            except Exception:
                candidate = getattr(fast, key, None)
            if candidate is not None:
                price = candidate
                break
        for key in ("currency",):
            try:
                currency = fast[key]
            except Exception:
                currency = getattr(fast, key, None)
            if currency:
                break
    if price is None:
        raise FetchError(f"Yahoo Finance returned no price for {ticker}")
    if not currency:
        currency = "INR" if ticker.upper().endswith((".NS", ".BO")) else "USD"
    return float(price), str(currency)
