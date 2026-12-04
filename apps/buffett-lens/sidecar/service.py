"""Tie a ticker to figures, a price, and the checklist."""

from __future__ import annotations

import copy
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from checklist import build_review, confirm_same_listing
from fetchers import fetch_edgar_ticker, fetch_india_statements, fetch_yahoo_price, http_get_json
from llm import narrate, speak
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


def host_failure_text(status: int, body: str) -> str:
    """Anthropic sends {error: {type, message}}. Keep both. Drop the rest of a huge body."""
    error_type = ""
    message = ""
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            error_type = str(error.get("type") or error.get("status") or "").strip()
            message = str(error.get("message") or "").strip()
        elif isinstance(error, str):
            message = error.strip()
    message = " ".join(message.split())
    if len(message) > 400:
        message = message[:400] + "..."
    if error_type and message:
        return f"HTTP {status} {error_type}: {message}"
    if message:
        return f"HTTP {status}: {message}"
    return f"HTTP {status}"


def _post_json(url: str, headers: dict, payload: dict) -> dict:
    import httpx

    with httpx.Client(timeout=45) as client:
        response = client.post(url, headers=headers, json=payload)
    if response.status_code >= 400:
        raise RuntimeError(host_failure_text(response.status_code, response.text))
    data = response.json()
    if not isinstance(data, dict):
        raise RuntimeError("model host returned an unexpected payload")
    return data


def _assemble(
    ticker: str,
    market: str = "auto",
    sample: bool = False,
    env: dict | None = None,
    *,
    fetch_us=fetch_edgar_ticker,
    fetch_in=fetch_india_statements,
    yahoo=fetch_yahoo_price,
    http_get=http_get_json,
) -> tuple[dict, dict, dict]:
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
    study = {
        "ticker": symbol,
        "market": resolved,
        "origin": origin,
        "origin_note": origin_note,
        "fundamentals": record,
        "price": price,
    }
    return study, review, settings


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
    study, review, settings = _assemble(
        ticker,
        market,
        sample,
        env,
        fetch_us=fetch_us,
        fetch_in=fetch_in,
        yahoo=yahoo,
        http_get=http_get,
    )
    study["review"] = narrate(review, study["fundamentals"], settings, http_post)
    return study


_SHARED = ("verdict", "verdict_reason", "intrinsic_value_range", "margin_of_safety", "disclaimer")


def _lock_shared(review: dict, base: dict) -> None:
    for field in _SHARED:
        review[field] = copy.deepcopy(base.get(field))


def _run_side(provider: str, base: dict, record: dict, env: dict, post) -> dict:
    review = copy.deepcopy(base)
    started = time.perf_counter()
    outcome = speak(review, record, env, post, provider)
    latency_ms = int(round((time.perf_counter() - started) * 1000))
    if outcome["ok"] and outcome["review"] is not None:
        _lock_shared(outcome["review"], base)
    written = outcome["review"] if outcome["ok"] else None
    return {
        "ok": bool(outcome["ok"]),
        "error": outcome["error"],
        "latency_ms": latency_ms,
        "usage": outcome["usage"],
        "model": outcome["model"],
        "mode": None if written is None else written.get("mode"),
        "mode_label": None if written is None else written.get("mode_label"),
        "mode_note": None if written is None else written.get("mode_note"),
        "review": written,
    }


def _differences(left: dict | None, right: dict | None) -> list[dict]:
    if not left or not right:
        return []
    found = []
    for step, other in zip(left.get("steps") or [], right.get("steps") or []):
        if str(step.get("assessment") or "").strip() != str(other.get("assessment") or "").strip():
            found.append({"id": step.get("id"), "title": step.get("title")})
    return found


def compare(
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
    """One computed study, then Claude and Gemini in parallel.

    The verdict, the band, and the currency check are copied from the
    computed review onto both sides. Only the checklist prose can differ.
    """
    study, base, settings = _assemble(
        ticker,
        market,
        sample,
        env,
        fetch_us=fetch_us,
        fetch_in=fetch_in,
        yahoo=yahoo,
        http_get=http_get,
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {
            pool.submit(_run_side, provider, base, study["fundamentals"], settings, http_post): provider
            for provider in ("anthropic", "gemini")
        }
        sides = {pending[future]: future.result() for future in pending}
    left = sides["anthropic"]["review"]
    right = sides["gemini"]["review"]
    differences = _differences(left, right)
    if sides["anthropic"]["ok"] and sides["gemini"]["ok"]:
        comparison_note = (
            "The checklist text matches."
            if not differences
            else "The writing differs on the steps listed here. The computed verdict does not."
        )
    else:
        comparison_note = (
            "One provider did not return checklist text, so the writing cannot be compared. "
            "The computed verdict is still shown."
        )
    study["shared"] = {field: copy.deepcopy(base.get(field)) for field in _SHARED}
    study["shared"]["steps"] = copy.deepcopy(base.get("steps"))
    study["anthropic"] = sides["anthropic"]
    study["gemini"] = sides["gemini"]
    study["differences"] = differences
    study["verdict_comparison"] = {
        "shared": base.get("verdict"),
        "differs": False,
        "note": (
            "The verdict, the owner-earnings band, and the currency check are computed once. "
            "They are the same on both sides."
        ),
    }
    study["comparison_note"] = comparison_note
    return study
