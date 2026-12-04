"""Small helpers for a normalized fundamentals record."""

from __future__ import annotations


# One share of the listing the statements and the quote both describe.
# An ADR, a different class, or an unknown ratio is a different basis.
LISTED_SHARE = "listed-share"


def fact(value: float, source: str, unit: str) -> dict:
    return {"value": float(value), "source": source, "unit": unit}


def val(year: dict | None, field: str) -> float | None:
    if not year:
        return None
    cell = year.get(field)
    if not isinstance(cell, dict):
        return None
    raw = cell.get("value")
    if raw is None:
        return None
    number = float(raw)
    return number


def add_gap(record: dict, text: str) -> None:
    gaps = record.setdefault("gaps", [])
    if text not in gaps:
        gaps.append(text)


def blank_record(
    *,
    ticker: str,
    name: str,
    market: str,
    currency: str,
    statement_source: str,
    statement_label: str,
    statement_note: str,
) -> dict:
    return {
        "ticker": ticker,
        "name": name,
        "market": market,
        "currency": currency,
        "fiscal_year_end_month": None,
        "statement_source": statement_source,
        "statement_label": statement_label,
        "statement_note": statement_note,
        "years": [],
        "gaps": [],
    }
