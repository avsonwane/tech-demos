"""How amounts are written.

INR uses the Indian system. One lakh is 1,00,000. One crore is 1,00,00,000.
One lakh crore is 1,00,000 crore (10^12). At or above one lakh crore the
figure is written in lakh crore, so 2.5e12 is ₹2.5 lakh crore rather than
2,50,000 crore. From one crore up to that line, write crore. From one lakh
up to one crore, write lakh. Below one lakh, write the number with two
decimal places. The integer part uses Indian digit grouping (12,34,56,789).
A negative amount keeps the minus sign in front of the rupee sign.

USD and every other currency stay on million, billion, and trillion.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

LAKH = 100_000
CRORE = 10_000_000
LAKH_CRORE = 1_000_000_000_000


def group_indian(whole: int) -> str:
    digits = str(abs(int(whole)))
    if len(digits) <= 3:
        return digits
    tail = digits[-3:]
    head = digits[:-3]
    parts: list[str] = []
    while head:
        parts.append(head[-2:])
        head = head[:-2]
    return ",".join(reversed(parts)) + "," + tail


def _scaled(number: float, unit: int) -> str:
    quantized = (Decimal(str(number)) / Decimal(unit)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    text = f"{quantized:.2f}"
    whole, frac = text.split(".")
    grouped = group_indian(int(whole))
    if frac == "00":
        return grouped
    return grouped + "." + frac.rstrip("0")


def format_inr(value: float) -> str:
    sign = "-" if value < 0 else ""
    number = abs(float(value))
    if number >= LAKH_CRORE:
        body = f"{_scaled(number, LAKH_CRORE)} lakh crore"
    elif number >= CRORE:
        body = f"{_scaled(number, CRORE)} crore"
    elif number >= LAKH:
        body = f"{_scaled(number, LAKH)} lakh"
    else:
        quantized = Decimal(str(number)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        whole, frac = f"{quantized:.2f}".split(".")
        body = group_indian(int(whole)) + "." + frac
    return f"{sign}₹{body}"


def _compact(value: float) -> str:
    sign = "-" if value < 0 else ""
    number = abs(value)
    for scale, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "k")):
        if number >= scale:
            return f"{sign}{number / scale:.1f}{suffix}"
    return f"{sign}{number:.2f}"


def format_amount(value: float, currency: str) -> str:
    code = (currency or "").strip().upper()
    if code == "INR":
        return format_inr(value)
    label = code or (currency or "")
    if abs(value) >= 1_000_000:
        return f"{label} {_compact(value)}"
    return f"{label} {value:,.2f}"
