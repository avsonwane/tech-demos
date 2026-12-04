"""Current price. Yahoo is the default. Fyers, Kite, and Breeze are optional.

Broker SDKs are not imported. Each quote is one HTTP call, and any failure
falls back to Yahoo. Credential values are stripped from notes.
"""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone
from urllib.parse import quote

from records import LISTED_SHARE
from redact import env_get, redact
from symbols import split_india

FYERS_URL = "https://api-t1.fyers.in/data/quotes"
KITE_URL = "https://api.kite.trade/quote"
BREEZE_URL = "https://api.icicidirect.com/breezeapi/api/v1/quotes"

LABELS = {
    "yahoo": "Yahoo Finance",
    "fyers": "Fyers",
    "kite": "Zerodha Kite",
    "breeze": "ICICI Breeze",
    "unavailable": "Unavailable",
}


class PriceError(RuntimeError):
    pass


def _configured(provider: str, env: dict) -> bool:
    if provider == "fyers":
        return bool(env_get(env, "FYERS_APP_ID") and env_get(env, "FYERS_ACCESS_TOKEN"))
    if provider == "kite":
        return bool(env_get(env, "KITE_API_KEY") and env_get(env, "KITE_ACCESS_TOKEN"))
    if provider == "breeze":
        return bool(
            env_get(env, "BREEZE_API_KEY")
            and env_get(env, "BREEZE_API_SECRET")
            and env_get(env, "BREEZE_SESSION_TOKEN")
            and env_get(env, "BREEZE_USER_ID")
        )
    return False


def _quote(value: float, currency: str, provider: str, note: str) -> dict:
    return {
        "value": float(value),
        "currency": currency,
        "share_basis": LISTED_SHARE,
        "provider": provider,
        "provider_label": LABELS[provider],
        "as_of": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "note": note.strip(),
    }


def _unavailable(currency: str, note: str) -> dict:
    return {
        "value": None,
        "currency": currency,
        "share_basis": None,
        "provider": "unavailable",
        "provider_label": LABELS["unavailable"],
        "as_of": None,
        "note": note.strip(),
    }


def fyers_symbol(ticker: str) -> str:
    exchange, root = split_india(ticker)
    return f"{exchange}:{root}-EQ"


def kite_symbol(ticker: str) -> str:
    exchange, root = split_india(ticker)
    return f"{exchange}:{root}"


def breeze_stock_code(ticker: str, env: dict) -> str:
    _exchange, root = split_india(ticker)
    mapping: dict[str, str] = {}
    raw = env_get(env, "BREEZE_STOCK_CODES")
    for part in raw.split(","):
        if ":" not in part:
            continue
        symbol, code = part.split(":", 1)
        if symbol.strip() and code.strip():
            mapping[symbol.strip().upper()] = code.strip().upper()
    return mapping.get(root, root)


def fetch_fyers(ticker: str, env: dict, http_get) -> float:
    symbol = fyers_symbol(ticker)
    payload = http_get(
        f"{FYERS_URL}?symbols={quote(symbol)}",
        {"Authorization": f"{env_get(env, 'FYERS_APP_ID')}:{env_get(env, 'FYERS_ACCESS_TOKEN')}"},
    )
    if not isinstance(payload, dict) or payload.get("s") != "ok":
        raise PriceError("Fyers quote was not ok")
    rows = payload.get("d") or []
    if not rows or rows[0].get("s") != "ok":
        raise PriceError("Fyers did not return this symbol")
    last = (rows[0].get("v") or {}).get("lp")
    if last is None:
        raise PriceError("Fyers last price was empty")
    return float(last)


def fetch_kite(ticker: str, env: dict, http_get) -> float:
    symbol = kite_symbol(ticker)
    payload = http_get(
        f"{KITE_URL}?i={quote(symbol)}",
        {
            "Authorization": f"token {env_get(env, 'KITE_API_KEY')}:{env_get(env, 'KITE_ACCESS_TOKEN')}",
            "X-Kite-Version": "3",
        },
    )
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise PriceError("Kite quote was not successful")
    row = (payload.get("data") or {}).get(symbol) or {}
    last = row.get("last_price")
    if last is None:
        raise PriceError("Kite last price was empty")
    return float(last)


def fetch_breeze(ticker: str, env: dict, http_get) -> float:
    exchange, _root = split_india(ticker)
    if exchange == "BSE":
        raise PriceError("Breeze's quote reference covers NSE, not BSE")
    body_obj = {
        "stock_code": breeze_stock_code(ticker, env),
        "exchange_code": "NSE",
        "product_type": "cash",
    }
    body = json.dumps(body_obj, separators=(",", ":"))
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    secret = env_get(env, "BREEZE_API_SECRET")
    checksum = hashlib.sha256((timestamp + body + secret).encode("utf-8")).hexdigest()
    session = base64.b64encode(
        f"{env_get(env, 'BREEZE_USER_ID')}:{env_get(env, 'BREEZE_SESSION_TOKEN')}".encode("ascii")
    ).decode("ascii")
    payload = http_get(
        BREEZE_URL,
        {
            "Content-Type": "application/json",
            "X-Checksum": f"token {checksum}",
            "X-Timestamp": timestamp,
            "X-AppKey": env_get(env, "BREEZE_API_KEY"),
            "X-SessionToken": session,
        },
        body,
    )
    if not isinstance(payload, dict) or payload.get("Error"):
        raise PriceError("Breeze quote returned an error")
    rows = payload.get("Success") or []
    if not rows or rows[0].get("ltp") is None:
        raise PriceError("Breeze last price was empty")
    return float(rows[0]["ltp"])


_FETCHERS = {
    "fyers": fetch_fyers,
    "kite": fetch_kite,
    "breeze": fetch_breeze,
}


def price_for(ticker: str, market: str, env: dict, yahoo, http_get) -> dict:
    """Pick a price. `yahoo(ticker)` returns (value, currency) or raises."""

    currency = "INR" if market == "IN" else "USD"
    notes: list[str] = []
    choice = env_get(env, "INDIA_PRICE_PROVIDER").lower()
    if market == "IN" and choice in _FETCHERS:
        if not _configured(choice, env):
            notes.append(
                f"{LABELS[choice]} is selected, but its key or token is missing, so the price is from Yahoo Finance."
            )
        else:
            try:
                value = _FETCHERS[choice](ticker, env, http_get)
                return _quote(value, "INR", choice, "")
            except Exception as exc:
                safe = redact(f"{exc.__class__.__name__}: {exc}", env)
                notes.append(f"{LABELS[choice]} did not return a price ({safe}). The price is from Yahoo Finance.")
    elif market == "IN" and choice not in {"", "yahoo", "yfinance"}:
        notes.append(
            f"INDIA_PRICE_PROVIDER is {choice!r}, which this app does not call. The price is from Yahoo Finance."
        )
    try:
        value, yahoo_currency = yahoo(ticker)
        return _quote(float(value), yahoo_currency or currency, "yahoo", " ".join(notes))
    except Exception as exc:
        safe = redact(f"{exc.__class__.__name__}: {exc}", env)
        extra = " ".join(notes)
        message = f"No price ({safe})."
        if extra:
            message = f"{extra} {message}"
        return _unavailable(currency, message)
