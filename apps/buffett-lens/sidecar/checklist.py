"""Deterministic 8-step checklist, verdict, and value range.

The range is a no-growth band on owner earnings per share. A multiple is a
shorthand for 1 / capitalization rate. It assumes owner earnings stay flat.
It is not a price target. Narrative from a model, when present, is applied
later and is not allowed to change these numbers or the verdict.
"""

from __future__ import annotations

from letters import letters_for
from records import LISTED_SHARE, val

STEP_ORDER = (
    ("circle", "Circle of competence"),
    ("business", "The business"),
    ("moat", "The moat"),
    ("numbers", "The numbers"),
    ("management", "Management"),
    ("price", "Price and margin of safety"),
    ("what_breaks", "What can go wrong"),
    ("temperament", "Temperament"),
)

VERDICTS = ("worth studying", "wait for price", "too hard")

DISCLAIMER = (
    "Not investment advice. This page is a study tool. It does not give a price target, "
    "and it does not say buy or sell. Berkshire Hathaway and the Buffett family do not endorse it. "
    "Adapted from the hft.md Warren Buffett pack."
)

INDEX_FUND = (
    "The 2013 letter's suggestion, for people who will not study businesses, is a low-cost S&P 500 index fund. "
    "Costs compound against the owner. That note is education, not a recommendation of any fund."
)


def _series(record: dict, field: str) -> list[tuple[int, float]]:
    rows = []
    for year in record.get("years") or []:
        number = val(year, field)
        if number is not None:
            rows.append((int(year["fy"]), number))
    return rows


def _latest(record: dict) -> dict | None:
    years = record.get("years") or []
    return years[-1] if years else None


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def _fmt_number(value: float, currency: str, unit: str) -> str:
    if unit == "ratio":
        return f"{value * 100:.1f}%"
    if unit == "shares":
        return f"{_compact(value)} shares"
    if abs(value) >= 1_000_000:
        return f"{currency} {_compact(value)}"
    return f"{currency} {value:,.2f}"


def _compact(value: float) -> str:
    sign = "-" if value < 0 else ""
    number = abs(value)
    for scale, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "k")):
        if number >= scale:
            return f"{sign}{number / scale:.1f}{suffix}"
    return f"{sign}{number:.2f}"


def _multiples(record: dict) -> tuple[int, int, str]:
    roes = [value for _fy, value in _series(record, "roe")]
    margins = [value for _fy, value in _series(record, "operating_margin")]
    average_roe = _mean(roes)
    steady = False
    if len(margins) >= 3 and average_roe is not None:
        center = _mean(margins) or 0
        variance = sum((item - center) ** 2 for item in margins) / len(margins)
        steady = variance**0.5 < 0.04
    if average_roe is not None and average_roe >= 0.18 and steady:
        return 12, 18, "return on equity is high and the operating margin has been steady"
    if average_roe is not None and average_roe >= 0.12:
        return 10, 15, "return on equity is in double digits"
    return 8, 12, "return on equity is ordinary, uneven, or missing"


def _value_range(record: dict) -> dict:
    currency = record.get("currency") or "USD"
    per_share = _series(record, "owner_earnings_per_share")[-3:]
    base = {
        "low": None,
        "high": None,
        "currency": currency,
        "per": "share",
        "method": (
            "No-growth band: average owner earnings per share, over up to three years, "
            "times a multiple. A multiple stands in for 1 divided by a capitalization rate. "
            "Owner earnings are assumed flat. This is not a price target."
        ),
        "multiple_low": None,
        "multiple_high": None,
        "owner_earnings_per_share": None,
        "years_used": [fy for fy, _value in per_share],
        "note": "",
    }
    positives = [(fy, value) for fy, value in per_share if value > 0]
    base["share_basis"] = _band_share_basis(record, [fy for fy, _value in positives])
    if len(positives) < 1:
        base["note"] = "Owner earnings per share are missing or not positive, so there is no band."
        return base
    average = _mean([value for _fy, value in positives]) or 0
    low_multiple, high_multiple, why = _multiples(record)
    base["low"] = round(average * low_multiple, 2)
    base["high"] = round(average * high_multiple, 2)
    base["multiple_low"] = low_multiple
    base["multiple_high"] = high_multiple
    base["owner_earnings_per_share"] = round(average, 4)
    base["note"] = (
        f"The band uses {low_multiple}× to {high_multiple}× because {why}. "
        "Growth is not added on top."
    )
    return base


def _band_share_basis(record: dict, years_used: list[int]) -> str | None:
    """The per-share unit of the band. None when the years do not agree, or never said."""
    if not years_used:
        return None
    by_fy = {year.get("fy"): year for year in record.get("years") or []}
    found: list[str] = []
    for fy in years_used:
        cell = (by_fy.get(fy) or {}).get("shares")
        basis = cell.get("basis") if isinstance(cell, dict) else None
        if not isinstance(basis, str) or not basis.strip():
            return None
        found.append(basis.strip())
    if len(set(found)) != 1:
        return None
    return found[0]


def confirm_same_listing(record: dict, price: dict | None) -> None:
    """A quote for this same ticker is one listed share when the statements say so.

    A quote that already names a basis is left alone, including a mismatch.
    """
    if not price or price.get("value") is None or price.get("share_basis"):
        return
    bases = []
    for year in record.get("years") or []:
        cell = year.get("shares")
        if isinstance(cell, dict) and cell.get("value") not in (None, 0):
            bases.append(cell.get("basis"))
    if bases and all(basis == LISTED_SHARE for basis in bases):
        price["share_basis"] = LISTED_SHARE


def withhold_reason(band: dict, price: dict | None) -> str | None:
    """Why the quote must not be subtracted from the band. None when they match.

    No foreign-exchange conversion. A missing price is not a mismatch; there is
    nothing on the page to compare. A missing band is the too-hard path.
    """
    if not price or price.get("value") is None or band.get("low") is None:
        return None
    problems: list[str] = []
    quote_ccy = str(price.get("currency") or "").strip().upper()
    band_ccy = str(band.get("currency") or "").strip().upper()
    if not quote_ccy or not band_ccy or quote_ccy != band_ccy:
        problems.append(
            f"Quote is in {quote_ccy or 'an unknown currency'}, "
            f"valuation is in {band_ccy or 'an unknown currency'}"
        )
    quote_basis = price.get("share_basis")
    band_basis = band.get("share_basis")
    quote_basis = quote_basis.strip() if isinstance(quote_basis, str) else ""
    band_basis = band_basis.strip() if isinstance(band_basis, str) else ""
    if not quote_basis or not band_basis:
        problems.append("Share basis could not be confirmed")
    elif quote_basis != band_basis:
        problems.append(
            f"Quote share basis is {quote_basis}, valuation share basis is {band_basis}"
        )
    if not problems:
        return None
    return ". ".join(problems) + " — verdict withheld"


def _hard_reasons(record: dict) -> list[str]:
    reasons = []
    revenues = _series(record, "revenue")
    owners = _series(record, "owner_earnings")
    if len(revenues) < 3:
        reasons.append("Fewer than three years of revenue are on the page, so the record is too short.")
    if not owners:
        reasons.append("Owner earnings cannot be computed from the lines we have.")
    elif owners[-1][1] <= 0:
        reasons.append("The latest owner-earnings figure is not positive.")
    latest = _latest(record)
    debt = val(latest, "debt")
    equity = val(latest, "equity")
    if debt is not None and equity not in (None, 0) and debt / equity > 3:
        reasons.append("Debt is more than three times equity.")
    if len(revenues) >= 3:
        earlier_peak = max(value for _fy, value in revenues[:-1])
        if earlier_peak > 0 and revenues[-1][1] < earlier_peak * 0.7:
            reasons.append("Revenue is down more than 30 percent from an earlier year in this window.")
    return reasons


def _verdict(record: dict, price: dict | None, band: dict) -> tuple[str | None, str]:
    reasons = _hard_reasons(record)
    if reasons or band.get("low") is None:
        if band.get("low") is None and not any("Owner earnings" in reason for reason in reasons):
            reasons.append("There is no owner-earnings band to compare with a price.")
        return "too hard", " ".join(reasons) if reasons else "The record is not solid enough to study from these lines."
    withheld = withhold_reason(band, price)
    if withheld:
        return None, withheld
    price_value = None if not price else price.get("value")
    if price_value is None:
        return (
            "worth studying",
            "The figures clear the rough bar, and no price is on the page, so the margin of safety cannot be judged yet.",
        )
    low = float(band["low"])
    if float(price_value) <= low * 0.75:
        return (
            "worth studying",
            "The price sits at least 25 percent under the low end of this no-growth band, and the record is not in the too-hard pile.",
        )
    return (
        "wait for price",
        "The business is readable enough to keep on the desk, but the price does not sit 25 percent under the low end of the band.",
    )


def _margin(record: dict, price: dict | None, band: dict) -> dict:
    quote_currency = str((price or {}).get("currency") or record.get("currency") or "USD").strip().upper()
    band_currency = str(band.get("currency") or record.get("currency") or "USD").strip().upper()
    price_value = None if not price else price.get("value")
    low = band.get("low")
    high = band.get("high")
    withheld = withhold_reason(band, price)
    gap = None
    if withheld:
        status = "not comparable"
        framing = withheld
    elif price_value is not None and low not in (None, 0):
        status = "comparable"
        gap = (float(low) - float(price_value)) / float(low)
    else:
        status = "not applicable"
    if withheld:
        framing = withheld
    elif price_value is None:
        framing = (
            "No price is on the page, so a margin of safety cannot be described. "
            "The Owner's Manual treats that margin as the gap between estimated value and the price. "
            "This is a description of the gap, not advice to act."
        )
    elif low is None:
        framing = (
            "There is no value band, so the price has nothing honest to be compared with. "
            "That missing band is part of why the verdict is too hard."
        )
    elif gap is not None and gap >= 0.25:
        framing = (
            f"The price of {_fmt_number(float(price_value), quote_currency, 'money')} sits "
            f"{gap * 100:.0f}% under the low end of {_fmt_number(float(low), band_currency, 'money')} "
            f"to {_fmt_number(float(high), band_currency, 'money')}. "
            "On this rough band, that is a wide gap. It is a reason to study the business, not a reason to buy."
        )
    elif gap is not None and gap >= 0:
        framing = (
            f"The price of {_fmt_number(float(price_value), quote_currency, 'money')} is under the low end "
            f"of {_fmt_number(float(low), band_currency, 'money')}, but not by 25 percent. "
            "The cushion the Owner's Manual asks for is thin on this band."
        )
    else:
        framing = (
            f"The price of {_fmt_number(float(price_value), quote_currency, 'money')} is above the low end "
            f"of {_fmt_number(float(low), band_currency, 'money')} to {_fmt_number(float(high), band_currency, 'money')}. "
            "On this no-growth sketch, the margin of safety is absent."
        )
    return {
        "status": status,
        "reason": withheld,
        "price": price_value,
        "price_currency": None if not price else price.get("currency"),
        "price_provider": None if not price else price.get("provider"),
        "price_provider_label": None if not price else price.get("provider_label"),
        "currency": quote_currency,
        "band_currency": band_currency,
        "share_basis": None if not price else price.get("share_basis"),
        "band_share_basis": band.get("share_basis"),
        "low": low,
        "high": high,
        "gap_to_low": None if gap is None else round(gap, 4),
        "framing": framing,
    }


def _step(step_id: str, title: str, assessment: str) -> dict:
    return {
        "id": step_id,
        "title": title,
        "assessment": assessment,
        "letters": letters_for(step_id),
    }


def _known_and_unknown(record: dict, price: dict | None, band: dict) -> tuple[list[str], list[str]]:
    currency = record.get("currency") or "USD"
    known = []
    revenues = _series(record, "revenue")
    if revenues:
        first_fy, first = revenues[0]
        last_fy, last = revenues[-1]
        known.append(
            f"Revenue runs from {_fmt_number(first, currency, 'money')} in FY{first_fy} "
            f"to {_fmt_number(last, currency, 'money')} in FY{last_fy} "
            f"({record.get('statement_label')})."
        )
    margins = _series(record, "operating_margin")
    if margins:
        known.append(
            "Operating margin in the latest year on the page is "
            f"{_fmt_number(margins[-1][1], currency, 'ratio')}."
        )
    cash_flows = _series(record, "free_cash_flow")
    if cash_flows:
        positive = sum(1 for _fy, value in cash_flows if value > 0)
        known.append(f"Free cash flow is positive in {positive} of {len(cash_flows)} years on the page.")
    shares = _series(record, "shares")
    if len(shares) >= 2:
        change = "fell" if shares[-1][1] < shares[0][1] else "rose" if shares[-1][1] > shares[0][1] else "held"
        known.append(
            f"Share count {change} from {_fmt_number(shares[0][1], currency, 'shares')} "
            f"to {_fmt_number(shares[-1][1], currency, 'shares')}."
        )
    if band.get("low") is not None:
        known.append(
            f"The no-growth owner-earnings band is {_fmt_number(band['low'], currency, 'money')} "
            f"to {_fmt_number(band['high'], currency, 'money')} per share."
        )
    if not known:
        known.append("Almost none of the core lines are present in this extract.")

    unknown = [
        "Whether this business sits inside your circle of competence. A ticker cannot answer that.",
        "The moat itself. Margins and returns can hint. They do not prove brand, cost, switching costs, a network, or a licence.",
        "Management candor, pay, and whether capital was used wisely. This extract has no letter to shareholders.",
    ]
    if shares and len(shares) >= 2 and shares[-1][1] < shares[0][1]:
        unknown.append("Whether any reduction in share count was a buyback done below value.")
    unknown.append(
        "How much of capital spending is maintenance rather than growth. Owner earnings use a labeled proxy."
    )
    if not price or price.get("value") is None:
        unknown.append("Today's price, so the margin of safety cannot be compared.")
    withheld = withhold_reason(band, price)
    if withheld:
        unknown.append(withheld)
    for gap in (record.get("gaps") or [])[:4]:
        unknown.append(gap)
    return known, unknown


def build_review(record: dict, price: dict | None) -> dict:
    currency = record.get("currency") or "USD"
    band = _value_range(record)
    verdict, reason = _verdict(record, price, band)
    margin = _margin(record, price, band)
    revenues = _series(record, "revenue")
    owners = _series(record, "owner_earnings")
    roes = _series(record, "roe")
    name = record.get("name") or record.get("ticker")

    if len(revenues) >= 3:
        direction = "higher" if revenues[-1][1] > revenues[0][1] else "lower" if revenues[-1][1] < revenues[0][1] else "flat"
        business = (
            f"{name} shows {len(revenues)} years of revenue here, and the latest year is {direction} than the first. "
            "Who pays, and why they keep paying, is not in the statement lines. That part is still yours to say in a sentence."
        )
    else:
        business = (
            f"{name} does not have three years of revenue in this extract. "
            "Without that, it is hard to say how the business has been making money."
        )

    if roes:
        moat = (
            f"Return on equity in the latest year is {_fmt_number(roes[-1][1], currency, 'ratio')}. "
            "A high, steady return can be what a moat leaves behind. It is not the moat. "
            "Nothing in this extract names the rival who is being held off."
        )
        if roes[-1][1] > 1:
            moat += (
                " A figure above 100% often means the equity base is small after buybacks, "
                "not that the business earns that rate on a normal pile of capital."
            )
    else:
        moat = "Return on equity is missing, so the numbers do not even offer a hint about a moat."

    if owners:
        numbers = (
            f"Latest owner earnings are {_fmt_number(owners[-1][1], currency, 'money')}. "
            "Free cash flow is on the table beside them. "
            "Owner earnings add back depreciation and subtract a maintenance-capex proxy, which is an estimate."
        )
    else:
        numbers = "Owner earnings are blank. Reported profit alone is not the cash an owner could take out."

    shares = _series(record, "shares")
    if len(shares) >= 2 and shares[-1][1] < shares[0][1]:
        management = (
            "The share count is lower than at the start of this window. That can be buybacks. "
            "The statements do not say if those shares were bought below value, and they say nothing about candor."
        )
    else:
        management = (
            "Share count is not falling in this window, and candor cannot be read from XBRL or a Yahoo table. "
            "Management stays mostly in what we don't know."
        )

    price_text = (
        f"{margin['framing']} The band is {band['note']}"
    )

    breaks = []
    latest = _latest(record)
    debt = val(latest, "debt")
    equity = val(latest, "equity")
    if debt is not None and equity not in (None, 0):
        breaks.append(f"Debt is {_fmt_number(debt / equity, currency, 'ratio')} of equity in the latest year.")
    elif debt is None:
        breaks.append("Debt is missing, which is itself a hole in the 'what breaks it' question.")
    if len(revenues) >= 2 and revenues[-1][1] < revenues[0][1]:
        breaks.append("Revenue is lower at the end of the window than at the start.")
    breaks.append("Customer concentration, fraud, and technology change are not in this extract.")
    what_breaks = " ".join(breaks)

    temperament = (
        "The useful test is whether you would still want the business if the market closed for five years. "
        f"{INDEX_FUND}"
    )

    circle = (
        "A filing can show that the reports exist. It cannot show that you understand the business well enough "
        "to guess what it looks like in ten years. If you cannot explain it, the master prompt says to call it too hard and stop. "
        "That call is yours. This page does not pretend to make it."
    )

    texts = {
        "circle": circle,
        "business": business,
        "moat": moat,
        "numbers": numbers,
        "management": management,
        "price": price_text,
        "what_breaks": what_breaks,
        "temperament": temperament,
    }
    steps = [_step(step_id, title, texts[step_id]) for step_id, title in STEP_ORDER]
    for index, step in enumerate(steps, start=1):
        step["n"] = index

    known, unknown = _known_and_unknown(record, price, band)
    return {
        "mode": "sample",
        "mode_label": "Deterministic sample",
        "mode_note": (
            "No model wrote this checklist. The sentences are computed from the figures above."
        ),
        "model": None,
        "verdict": verdict,
        "verdict_reason": reason,
        "known": known,
        "unknown": unknown,
        "next_question": (
            "Can you explain, in a few sentences a friend would follow, how this company gets paid "
            "and why a rival cannot take that payment away?"
        ),
        "intrinsic_value_range": band,
        "margin_of_safety": margin,
        "steps": steps,
        "disclaimer": DISCLAIMER,
        "index_fund_note": INDEX_FUND,
        "source": {
            "title": "hft.md Warren Buffett pack",
            "url": "https://hft.md/warren-buffett",
            "bookmark": "https://x.com/RitOnchain/status/2128140179294818775",
        },
    }
