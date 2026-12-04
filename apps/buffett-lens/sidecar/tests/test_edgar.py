from edgar import normalize_edgar
from ratios import enrich


def _row(fy, val, filed, form="10-K", fp="FY", end=None, start=None):
    row = {
        "fy": fy,
        "fp": fp,
        "form": form,
        "filed": filed,
        "end": end or f"{fy}-09-28",
        "val": val,
        "accn": "0001",
        "frame": f"CY{fy}",
    }
    if start:
        row["start"] = start
    return row


def _facts(tags):
    usgaap = {}
    for tag, rows in tags.items():
        unit = "shares" if "Shares" in tag or tag.endswith("SharesOutstanding") else "USD"
        usgaap[tag] = {"units": {unit: rows}}
    return {"entityName": "Example Corp", "cik": 1, "facts": {"us-gaap": usgaap}}


def _full_tags(years):
    tags = {
        "RevenueFromContractWithCustomerExcludingAssessedTax": [],
        "OperatingIncomeLoss": [],
        "NetIncomeLoss": [],
        "DepreciationDepletionAndAmortization": [],
        "StockholdersEquity": [],
        "LongTermDebtNoncurrent": [],
        "DebtCurrent": [],
        "CashAndCashEquivalentsAtCarryingValue": [],
        "NetCashProvidedByUsedInOperatingActivities": [],
        "PaymentsToAcquirePropertyPlantAndEquipment": [],
        "WeightedAverageNumberOfDilutedSharesOutstanding": [],
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxes": [],
        "IncomeTaxExpenseBenefit": [],
    }
    for index, fy in enumerate(years):
        revenue = 100 + index * 10
        tags["RevenueFromContractWithCustomerExcludingAssessedTax"].append(_row(fy, revenue, f"{fy}-11-01"))
        tags["OperatingIncomeLoss"].append(_row(fy, revenue * 0.3, f"{fy}-11-01"))
        tags["NetIncomeLoss"].append(_row(fy, revenue * 0.2, f"{fy}-11-01"))
        tags["DepreciationDepletionAndAmortization"].append(_row(fy, 5, f"{fy}-11-01"))
        tags["StockholdersEquity"].append(_row(fy, 80 + index * 10, f"{fy}-11-01"))
        tags["LongTermDebtNoncurrent"].append(_row(fy, 20, f"{fy}-11-01"))
        tags["DebtCurrent"].append(_row(fy, 5, f"{fy}-11-01"))
        tags["CashAndCashEquivalentsAtCarryingValue"].append(_row(fy, 15, f"{fy}-11-01"))
        tags["NetCashProvidedByUsedInOperatingActivities"].append(_row(fy, 28, f"{fy}-11-01"))
        tags["PaymentsToAcquirePropertyPlantAndEquipment"].append(_row(fy, 4, f"{fy}-11-01"))
        tags["WeightedAverageNumberOfDilutedSharesOutstanding"].append(_row(fy, 10, f"{fy}-11-01"))
        tags["IncomeLossFromContinuingOperationsBeforeIncomeTaxes"].append(_row(fy, 25, f"{fy}-11-01"))
        tags["IncomeTaxExpenseBenefit"].append(_row(fy, 5, f"{fy}-11-01"))
    return tags


def test_ignores_quarterly_and_prefers_amended_10k():
    tags = _full_tags([2023])
    tags["RevenueFromContractWithCustomerExcludingAssessedTax"] = [
        _row(2023, 100, "2023-11-01", end="2023-09-30"),
        _row(2023, 999, "2023-08-01", form="10-Q", fp="Q3"),
        _row(2023, 110, "2024-02-01", form="10-K/A", end="2023-09-30"),
    ]
    tags["SalesRevenueNet"] = [_row(2023, 1, "2024-03-01")]
    record = normalize_edgar(_facts(tags), "EXM")
    assert record["market"] == "US"
    assert record["currency"] == "USD"
    assert record["statement_source"] == "sec-edgar"
    assert record["fiscal_year_end_month"] == 9
    assert len(record["years"]) == 1
    assert record["years"][0]["revenue"]["value"] == 110
    assert record["years"][0]["revenue"]["source"] == "sec-edgar"
    assert record["years"][0]["debt"]["value"] == 25


def test_comparative_columns_stay_separate_and_short_stubs_drop():
    tags = _full_tags([2024, 2025, 2026])
    tags["RevenueFromContractWithCustomerExcludingAssessedTax"] = [
        _row(2026, 100, "2026-11-03", end="2024-09-28", start="2023-10-01"),
        _row(2026, 110, "2026-11-03", end="2025-09-27", start="2024-09-29"),
        _row(2026, 120, "2026-11-03", end="2026-09-26", start="2025-09-28"),
        _row(2026, 999, "2026-11-03", end="2026-09-26", start="2026-07-01"),
    ]
    record = normalize_edgar(_facts(tags), "AAPL")
    revenues = {year["fy"]: year["revenue"]["value"] for year in record["years"]}
    assert revenues == {2024: 100, 2025: 110, 2026: 120}


def test_revenue_tag_fallback_and_long_term_debt_is_not_double_counted():
    tags = _full_tags([2022])
    del tags["RevenueFromContractWithCustomerExcludingAssessedTax"]
    tags["Revenues"] = [_row(2022, 50, "2022-11-01")]
    del tags["LongTermDebtNoncurrent"]
    del tags["DebtCurrent"]
    tags["LongTermDebt"] = [_row(2022, 40, "2022-11-01")]
    tags["DebtCurrent"] = [_row(2022, 9, "2022-11-01")]
    tags["CommercialPaper"] = [_row(2022, 3, "2022-11-01")]
    record = normalize_edgar(_facts(tags), "exm")
    assert record["ticker"] == "EXM"
    assert record["years"][0]["revenue"]["value"] == 50
    assert record["years"][0]["debt"]["value"] == 43


def test_owner_earnings_and_a_gap_when_depreciation_is_absent():
    record = enrich(normalize_edgar(_facts(_full_tags([2021, 2022, 2023])), "EXM"))
    latest = record["years"][-1]
    assert latest["operating_margin"]["source"] == "computed"
    assert latest["operating_margin"]["unit"] == "ratio"
    assert latest["free_cash_flow"]["value"] == 24
    # net 24 (120 * 0.2) + depreciation 5 − maintenance min(5, 4) = 25
    assert latest["owner_earnings"]["value"] == 25
    assert latest["owner_earnings_per_share"]["value"] == 2.5
    assert latest["roe"]["source"] == "computed"
    assert any("owner earnings" in gap for gap in record["gaps"]) is False

    thin = _full_tags([2024])
    thin["DepreciationDepletionAndAmortization"] = []
    gappy = enrich(normalize_edgar(_facts(thin), "EXM"))
    assert "owner_earnings" not in gappy["years"][0]
    assert any("owner earnings" in gap for gap in gappy["gaps"])
