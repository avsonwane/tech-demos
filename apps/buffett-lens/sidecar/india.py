"""Yahoo Finance annual statements → the shared fundamentals schema.

yfinance frames are converted to dicts before this module runs, so tests
do not import yfinance. Capital spending is stored as a positive outflow.
Indian fiscal years usually end in March; the year number is the period-end year.
"""

from __future__ import annotations

from records import LISTED_SHARE, add_gap, blank_record, fact

SOURCE = "yahoo-finance"
MAX_YEARS = 6

ALIASES: dict[str, tuple[str, ...]] = {
    "revenue": ("total revenue", "operating revenue"),
    "operating_income": ("operating income", "ebit"),
    "net_income": ("net income", "net income common stockholders"),
    "depreciation": (
        "depreciation and amortization",
        "depreciation amortization depletion",
        "reconciled depreciation",
    ),
    "equity": (
        "stockholders equity",
        "common stock equity",
        "total equity gross minority interest",
    ),
    "debt": ("total debt",),
    "cash": (
        "cash and cash equivalents",
        "cash cash equivalents and short term investments",
    ),
    "operating_cash_flow": (
        "operating cash flow",
        "cash flow from continuing operating activities",
    ),
    "capex": ("capital expenditure",),
    "shares": (
        "diluted average shares",
        "basic average shares",
        "ordinary shares number",
        "share issued",
    ),
    "pretax_income": ("pretax income",),
    "tax": ("tax provision",),
}

LONG_DEBT = ("long term debt", "long term debt and capital lease obligation")
CURRENT_DEBT = ("current debt", "current debt and capital lease obligation")
SPEND_FIELDS = {"capex"}


def _period_key(raw: str) -> tuple[int, str] | None:
    text = str(raw).strip()[:10]
    parts = text.split("-")
    if len(parts) != 3:
        return None
    try:
        year = int(parts[0])
        month = int(parts[1])
        day = int(parts[2])
    except ValueError:
        return None
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    return year, f"{year:04d}-{month:02d}-{day:02d}"


def _rows_by_name(block: dict | None) -> dict[str, dict]:
    named: dict[str, dict] = {}
    for name, series in (block or {}).items():
        if isinstance(series, dict):
            named[str(name).strip().lower()] = series
    return named


def _field_series(blocks: dict[str, dict], aliases: tuple[str, ...]) -> dict[int, tuple[float, str]]:
    found: dict[int, tuple[float, str]] = {}
    for alias in aliases:
        series = None
        for block in blocks.values():
            if alias in block:
                series = block[alias]
                break
        if series is None:
            continue
        for raw_period, raw_value in series.items():
            parsed = _period_key(str(raw_period))
            if parsed is None or raw_value is None:
                continue
            fy, period_end = parsed
            if fy in found:
                continue
            try:
                number = float(raw_value)
            except (TypeError, ValueError):
                continue
            found[fy] = (number, period_end)
    return found


def _sum_debt(blocks: dict[str, dict]) -> dict[int, tuple[float, str]]:
    long_term = _field_series(blocks, LONG_DEBT)
    current = _field_series(blocks, CURRENT_DEBT)
    summed: dict[int, tuple[float, str]] = {}
    for fy in set(long_term) | set(current):
        if fy in long_term and fy in current:
            total = long_term[fy][0] + current[fy][0]
            summed[fy] = (total, long_term[fy][1])
        elif fy in long_term:
            summed[fy] = long_term[fy]
    return summed


def normalize_india(
    statements: dict,
    ticker: str,
    name: str | None = None,
    currency: str = "INR",
) -> dict:
    blocks = {
        "income": _rows_by_name(statements.get("income")),
        "balance": _rows_by_name(statements.get("balance")),
        "cashflow": _rows_by_name(statements.get("cashflow")),
    }
    series = {field: _field_series(blocks, aliases) for field, aliases in ALIASES.items()}
    if not series["debt"]:
        series["debt"] = _sum_debt(blocks)

    years_present: set[int] = set()
    for values in series.values():
        years_present.update(values)
    chosen_years = sorted(years_present)[-MAX_YEARS:]

    record = blank_record(
        ticker=ticker.upper(),
        name=name or ticker.upper(),
        market="IN",
        currency=currency or "INR",
        statement_source=SOURCE,
        statement_label="Yahoo Finance",
        statement_note=(
            "Annual income, balance sheet, and cash flow from Yahoo Finance via yfinance. "
            f"Unofficial. Figures are in {currency or 'INR'}. "
            "Indian fiscal years usually end in March. A missing line stays missing."
            + (
                " Yahoo reported this company in a currency other than INR."
                if (currency or "INR") != "INR"
                else ""
            )
        ),
    )
    if not chosen_years:
        add_gap(record, "Yahoo Finance returned no annual statement lines for this ticker.")
        return record

    for fy in chosen_years:
        year: dict = {"fy": fy, "period_end": None}
        for field, values in series.items():
            if fy not in values:
                continue
            number, period_end = values[fy]
            if field in SPEND_FIELDS:
                number = abs(number)
            unit = "shares" if field == "shares" else record["currency"]
            year[field] = fact(number, SOURCE, unit)
            if field == "shares":
                year[field]["basis"] = LISTED_SHARE
            if year["period_end"] is None:
                year["period_end"] = period_end
        record["years"].append(year)

    latest_end = record["years"][-1].get("period_end")
    if isinstance(latest_end, str) and len(latest_end) >= 7:
        record["fiscal_year_end_month"] = int(latest_end[5:7])
    return record
