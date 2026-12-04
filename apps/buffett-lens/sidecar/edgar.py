"""SEC EDGAR companyfacts (XBRL) → the shared fundamentals schema.

Annual rows are 10-K and 10-K/A facts with fp == FY. A fact is keyed by its
period `end`, not by `fy`: every comparative column in one 10-K shares that
filing's fiscal year. When `start` is present, the span must be about a year
so a short stub labeled FY is dropped. The latest `filed` date wins for an
end date. The first tag in each list that has a period supplies it.
"""

from __future__ import annotations

from datetime import date

from records import LISTED_SHARE, add_gap, blank_record, fact

MONEY = "USD"
SHARES = "shares"

REVENUE_TAGS = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)
OPERATING_TAGS = ("OperatingIncomeLoss",)
NET_INCOME_TAGS = ("NetIncomeLoss",)
DEPRECIATION_TAGS = (
    "DepreciationDepletionAndAmortization",
    "DepreciationAndAmortization",
)
EQUITY_TAGS = ("StockholdersEquity",)
CASH_TAGS = (
    "CashAndCashEquivalentsAtCarryingValue",
    "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
)
CFO_TAGS = ("NetCashProvidedByUsedInOperatingActivities",)
CAPEX_TAGS = (
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
)
SHARES_TAGS = (
    "WeightedAverageNumberOfDilutedSharesOutstanding",
    "WeightedAverageNumberOfSharesOutstandingBasic",
    "CommonStockSharesOutstanding",
)
PRETAX_TAGS = (
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxes",
)
TAX_TAGS = ("IncomeTaxExpenseBenefit",)

DEBT_NONCURRENT = ("LongTermDebtNoncurrent",)
DEBT_CURRENT = ("DebtCurrent", "LongTermDebtCurrent")
DEBT_TOTAL = ("LongTermDebt",)
DEBT_PAPER = ("CommercialPaper", "ShortTermBorrowings")

ANNUAL_FORMS = {"10-K", "10-K/A"}
SOURCE = "sec-edgar"
MAX_YEARS = 6


def _full_year(row: dict) -> bool:
    """Keep instant facts, and flow facts whose span is about one year."""

    start = row.get("start")
    end = row.get("end")
    if not isinstance(end, str) or len(end) < 10:
        return False
    if not isinstance(start, str) or len(start) < 10:
        return True
    try:
        span = (date.fromisoformat(end[:10]) - date.fromisoformat(start[:10])).days
    except ValueError:
        return False
    return 300 <= span <= 400


def _year_ending(end: str) -> int | None:
    try:
        return date.fromisoformat(end[:10]).year
    except ValueError:
        return None


def _annual_rows(payload: dict, tag: str, unit: str) -> dict[int, dict]:
    node = payload.get("facts", {}).get("us-gaap", {}).get(tag, {})
    rows = node.get("units", {}).get(unit, [])
    chosen: dict[str, dict] = {}
    for row in rows:
        if row.get("fp") != "FY" or row.get("form") not in ANNUAL_FORMS:
            continue
        if "val" not in row or not _full_year(row):
            continue
        end = str(row.get("end"))[:10]
        current = chosen.get(end)
        if current is None or str(row.get("filed") or "") >= str(current.get("filed") or ""):
            chosen[end] = row
    by_year: dict[int, dict] = {}
    for end, row in chosen.items():
        year = _year_ending(end)
        if year is None:
            continue
        current = by_year.get(year)
        if current is None or end >= str(current.get("end"))[:10]:
            by_year[year] = row
    return by_year


def _merge(payload: dict, tags: tuple[str, ...], unit: str) -> tuple[dict[int, float], dict[int, str | None]]:
    values: dict[int, float] = {}
    ends: dict[int, str | None] = {}
    for tag in tags:
        for fy, row in _annual_rows(payload, tag, unit).items():
            if fy in values:
                continue
            values[fy] = float(row["val"])
            ends[fy] = row.get("end")
    return values, ends


def _debt(payload: dict) -> tuple[dict[int, float], dict[int, str | None]]:
    """Term debt plus commercial paper.

    LongTermDebt already includes the current portion, so it is not added to
    DebtCurrent. Commercial paper sits outside that tag.
    """

    noncurrent, noncurrent_end = _merge(payload, DEBT_NONCURRENT, MONEY)
    current, current_end = _merge(payload, DEBT_CURRENT, MONEY)
    total, total_end = _merge(payload, DEBT_TOTAL, MONEY)
    paper, paper_end = _merge(payload, DEBT_PAPER, MONEY)
    values: dict[int, float] = {}
    ends: dict[int, str | None] = {}
    for fy in set(noncurrent) | set(current) | set(total) | set(paper):
        extra = paper.get(fy, 0.0)
        if fy in total:
            values[fy] = total[fy] + extra
            ends[fy] = total_end.get(fy) or paper_end.get(fy)
        elif fy in noncurrent and fy in current:
            values[fy] = noncurrent[fy] + current[fy] + extra
            ends[fy] = noncurrent_end.get(fy) or current_end.get(fy)
        elif fy in noncurrent:
            values[fy] = noncurrent[fy] + extra
            ends[fy] = noncurrent_end.get(fy)
        elif fy in current:
            values[fy] = current[fy] + extra
            ends[fy] = current_end.get(fy)
        else:
            values[fy] = extra
            ends[fy] = paper_end.get(fy)
    return values, ends


def normalize_edgar(payload: dict, ticker: str, name: str | None = None) -> dict:
    fields = {
        "revenue": _merge(payload, REVENUE_TAGS, MONEY),
        "operating_income": _merge(payload, OPERATING_TAGS, MONEY),
        "net_income": _merge(payload, NET_INCOME_TAGS, MONEY),
        "depreciation": _merge(payload, DEPRECIATION_TAGS, MONEY),
        "equity": _merge(payload, EQUITY_TAGS, MONEY),
        "cash": _merge(payload, CASH_TAGS, MONEY),
        "operating_cash_flow": _merge(payload, CFO_TAGS, MONEY),
        "capex": _merge(payload, CAPEX_TAGS, MONEY),
        "shares": _merge(payload, SHARES_TAGS, SHARES),
        "pretax_income": _merge(payload, PRETAX_TAGS, MONEY),
        "tax": _merge(payload, TAX_TAGS, MONEY),
        "debt": _debt(payload),
    }
    years_present: set[int] = set()
    for values, _ends in fields.values():
        years_present.update(values)
    chosen_years = sorted(years_present)[-MAX_YEARS:]

    record = blank_record(
        ticker=ticker.upper(),
        name=name or payload.get("entityName") or ticker.upper(),
        market="US",
        currency="USD",
        statement_source=SOURCE,
        statement_label="SEC EDGAR",
        statement_note=(
            "Annual 10-K figures from the SEC companyfacts XBRL feed. "
            "Tags differ by filer. A missing line stays missing."
        ),
    )
    if not chosen_years:
        add_gap(record, "No annual 10-K figures were found in this companyfacts extract.")
        return record

    spend_fields = {"capex"}
    for fy in chosen_years:
        year: dict = {"fy": fy, "period_end": None}
        for field, (values, ends) in fields.items():
            if fy not in values:
                continue
            number = values[fy]
            if field in spend_fields:
                number = abs(number)
            unit = SHARES if field == "shares" else MONEY
            year[field] = fact(number, SOURCE, unit)
            if field == "shares":
                year[field]["basis"] = LISTED_SHARE
            if year["period_end"] is None and ends.get(fy):
                year["period_end"] = ends[fy]
        record["years"].append(year)

    latest_end = record["years"][-1].get("period_end")
    if isinstance(latest_end, str) and len(latest_end) >= 7:
        record["fiscal_year_end_month"] = int(latest_end[5:7])
    return record
