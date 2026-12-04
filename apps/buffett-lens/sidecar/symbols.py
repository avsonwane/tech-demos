"""Ticker shapes for the US and India desks."""

from __future__ import annotations

import re

_TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,24}")


class TickerError(ValueError):
    pass


def clean_ticker(raw: str) -> str:
    text = " ".join((raw or "").strip().upper().split())
    text = text.replace(" ", "")
    if not text or not _TICKER.fullmatch(text):
        raise TickerError("Enter a ticker such as AAPL, RELIANCE.NS, or TCS.BO.")
    return text


def resolve_ticker(raw: str, market: str) -> tuple[str, str]:
    """Return (symbol, market) where market is US or IN.

    A .NS or .BO suffix always means India. The India control appends .NS
    when the box has a bare symbol.
    """

    choice = (market or "auto").strip().upper()
    if choice not in {"AUTO", "US", "IN"}:
        raise TickerError("Market must be auto, US, or IN.")
    symbol = clean_ticker(raw)
    if symbol.endswith(".NS") or symbol.endswith(".BO"):
        return symbol, "IN"
    if choice == "IN":
        return f"{symbol}.NS", "IN"
    return symbol, "US"


def split_india(symbol: str) -> tuple[str, str]:
    """Return (exchange, root) for an Indian symbol. Bare symbols default to NSE."""

    upper = symbol.upper()
    if upper.endswith(".NS"):
        return "NSE", upper[:-3]
    if upper.endswith(".BO"):
        return "BSE", upper[:-3]
    return "NSE", upper
