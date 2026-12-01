"""Turn query rows into values ``JSONResponse`` can dump.

Postgres numeric columns arrive as ``decimal.Decimal``. Dates, UUIDs, bytea,
and NaN show up the same way. Starlette's ``JSONResponse`` calls ``json.dumps``
directly, so one of those cells is an HTTP 500 for the whole answer.
"""

from __future__ import annotations

import math
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi.encoders import jsonable_encoder


def _decimal(value: Decimal) -> int | float | str | None:
    if value.is_nan() or value.is_infinite():
        return None
    if value == value.to_integral_value():
        try:
            return int(value)
        except (OverflowError, ValueError):
            return str(value)
    try:
        as_float = float(value)
    except (OverflowError, ValueError):
        return str(value)
    if math.isnan(as_float) or math.isinf(as_float):
        return str(value)
    return as_float


def _real(value: Any) -> float | None:
    number = float(value)
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def _when(value: Any) -> str | None:
    try:
        text = value.isoformat()
    except (ValueError, OSError):
        return None
    if text == "NaT":
        return None
    return text


def _bytes(value: bytes | memoryview) -> str:
    return f"<{len(bytes(value))} bytes>"


_ENCODERS: dict[type, Any] = {
    Decimal: _decimal,
    datetime: _when,
    date: _when,
    time: _when,
    UUID: str,
    bytes: _bytes,
    memoryview: _bytes,
    float: _real,
}

try:
    import numpy as np

    _ENCODERS[np.integer] = lambda value: int(value)
    _ENCODERS[np.floating] = _real
    _ENCODERS[np.bool_] = bool
except Exception:
    np = None  # type: ignore[assignment]


def to_jsonable(value: Any) -> Any:
    """``jsonable_encoder`` plus the warehouse types it would otherwise drop."""
    return jsonable_encoder(value, custom_encoder=_ENCODERS)
