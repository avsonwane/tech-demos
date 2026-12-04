"""Margins, returns, free cash flow, and owner earnings.

Owner earnings follow the 1986 letter as far as the statements allow:
net income + depreciation − a maintenance-capex proxy. The proxy is the
lesser of depreciation and total capital spending. The filing does not
split maintenance from growth, and the gap list says so.
"""

from __future__ import annotations

from records import LISTED_SHARE, add_gap, fact, val

STATUTORY_TAX = {"US": 0.21, "IN": 0.25}


def _set(year: dict, field: str, value: float, unit: str) -> None:
    year[field] = fact(value, "computed", unit)


def enrich(record: dict) -> dict:
    years = record.get("years") or []
    currency = record.get("currency") or "USD"
    market = record.get("market") or "US"
    for index, year in enumerate(years):
        fy = year.get("fy")
        shares_cell = year.get("shares")
        if (
            isinstance(shares_cell, dict)
            and not shares_cell.get("basis")
            and shares_cell.get("source") in {"sec-edgar", "yahoo-finance"}
        ):
            shares_cell["basis"] = LISTED_SHARE
        revenue = val(year, "revenue")
        operating = val(year, "operating_income")
        net = val(year, "net_income")
        if revenue is None:
            add_gap(record, f"FY{fy} revenue is missing.")
        else:
            if revenue != 0 and operating is not None:
                _set(year, "operating_margin", operating / revenue, "ratio")
            elif operating is None:
                add_gap(record, f"FY{fy} operating margin: operating income is missing.")
            if revenue != 0 and net is not None:
                _set(year, "net_margin", net / revenue, "ratio")
            elif net is None:
                add_gap(record, f"FY{fy} net margin: net income is missing.")

        equity = val(year, "equity")
        prior_equity = val(years[index - 1], "equity") if index else None
        if net is None or equity in (None, 0):
            add_gap(record, f"FY{fy} return on equity: net income or equity is missing.")
        else:
            if prior_equity not in (None, 0):
                base = (equity + prior_equity) / 2
                year["roe_basis"] = "average equity"
            else:
                base = equity
                year["roe_basis"] = "ending equity"
            if base == 0:
                add_gap(record, f"FY{fy} return on equity: equity base is zero.")
            else:
                _set(year, "roe", net / base, "ratio")

        cash_flow = val(year, "operating_cash_flow")
        capex = val(year, "capex")
        if cash_flow is None or capex is None:
            add_gap(record, f"FY{fy} free cash flow: operating cash flow or capital spending is missing.")
        else:
            _set(year, "free_cash_flow", cash_flow - capex, currency)

        depreciation = val(year, "depreciation")
        if net is None or depreciation is None or depreciation <= 0 or capex is None:
            add_gap(
                record,
                f"FY{fy} owner earnings: net income, depreciation, or capital spending is missing.",
            )
        else:
            maintenance = min(depreciation, capex)
            _set(year, "maintenance_capex", maintenance, currency)
            owner = net + depreciation - maintenance
            _set(year, "owner_earnings", owner, currency)
            year["owner_earnings_note"] = (
                "Maintenance capex is estimated as the lesser of depreciation and total capital spending. "
                "The 1986 letter wants the spending required to hold competitive position and unit volume, "
                "which the statements do not isolate."
            )
            shares = val(year, "shares")
            if shares in (None, 0):
                add_gap(record, f"FY{fy} owner earnings per share: share count is missing.")
            else:
                _set(year, "owner_earnings_per_share", owner / shares, currency)

        _roic(record, year, market)
    return record


def _roic(record: dict, year: dict, market: str) -> None:
    fy = year.get("fy")
    operating = val(year, "operating_income")
    equity = val(year, "equity")
    debt = val(year, "debt")
    cash = val(year, "cash")
    if operating is None or equity is None or debt is None or cash is None:
        add_gap(record, f"FY{fy} return on capital: operating income, equity, debt, or cash is missing.")
        return
    invested = equity + debt - cash
    if invested <= 0:
        add_gap(record, f"FY{fy} return on capital: invested capital (equity + debt − cash) is not positive.")
        return
    rate, basis = _tax_rate(year, market)
    year["tax_rate_basis"] = basis
    nopat = operating * (1 - rate)
    _set(year, "roic", nopat / invested, "ratio")


def _tax_rate(year: dict, market: str) -> tuple[float, str]:
    pretax = val(year, "pretax_income")
    tax = val(year, "tax")
    if pretax not in (None, 0) and tax is not None and pretax > 0:
        rate = tax / pretax
        if 0 <= rate <= 0.5:
            return rate, "tax provision ÷ pretax income"
    fallback = STATUTORY_TAX.get(market, 0.21)
    label = "21% US stand-in" if market == "US" else "25% India stand-in"
    return fallback, label
