from india import normalize_india
from ratios import enrich


def _series(rows):
    return {period: value for period, value in rows}


def _statements():
    return {
        "income": {
            "Total Revenue": _series([("2022-03-31", 100), ("2023-03-31", 110), ("2024-03-31", 120)]),
            "Operating Income": _series([("2022-03-31", 30), ("2023-03-31", 33), ("2024-03-31", 36)]),
            "Net Income": _series([("2022-03-31", 20), ("2023-03-31", 22), ("2024-03-31", 24)]),
            "Diluted Average Shares": _series([("2022-03-31", 10), ("2023-03-31", 9.5), ("2024-03-31", 9)]),
            "Pretax Income": _series([("2022-03-31", 25), ("2023-03-31", 28), ("2024-03-31", 30)]),
            "Tax Provision": _series([("2022-03-31", 5), ("2023-03-31", 6), ("2024-03-31", 6)]),
        },
        "balance": {
            "Stockholders Equity": _series([("2022-03-31", 80), ("2023-03-31", 90), ("2024-03-31", 100)]),
            "Total Debt": _series([("2022-03-31", 10), ("2023-03-31", 10), ("2024-03-31", 12)]),
            "Cash And Cash Equivalents": _series([("2022-03-31", 20), ("2023-03-31", 22), ("2024-03-31", 25)]),
        },
        "cashflow": {
            "Operating Cash Flow": _series([("2022-03-31", 28), ("2023-03-31", 30), ("2024-03-31", 32)]),
            "Capital Expenditure": _series([("2022-03-31", -4), ("2023-03-31", -4), ("2024-03-31", -5)]),
            "Depreciation And Amortization": _series([("2022-03-31", 5), ("2023-03-31", 5), ("2024-03-31", 6)]),
        },
    }


def test_india_schema_uses_inr_and_march_year_end():
    record = normalize_india(_statements(), "infy.ns", "Infosys", "INR")
    assert record["ticker"] == "INFY.NS"
    assert record["market"] == "IN"
    assert record["currency"] == "INR"
    assert record["statement_source"] == "yahoo-finance"
    assert record["fiscal_year_end_month"] == 3
    assert [year["fy"] for year in record["years"]] == [2022, 2023, 2024]
    assert record["years"][-1]["revenue"]["value"] == 120
    assert record["years"][-1]["revenue"]["source"] == "yahoo-finance"
    assert record["years"][-1]["revenue"]["unit"] == "INR"
    assert record["years"][-1]["capex"]["value"] == 5
    assert "Figures are in INR" in record["statement_note"]
    assert "other than INR" not in record["statement_note"]


def test_debt_can_be_summed_and_ratios_are_computed():
    statements = _statements()
    del statements["balance"]["Total Debt"]
    statements["balance"]["Long Term Debt"] = _series(
        [("2022-03-31", 8), ("2023-03-31", 8), ("2024-03-31", 9)]
    )
    statements["balance"]["Current Debt"] = _series(
        [("2022-03-31", 2), ("2023-03-31", 2), ("2024-03-31", 3)]
    )
    record = enrich(normalize_india(statements, "INFY.NS", "Infosys"))
    latest = record["years"][-1]
    assert latest["debt"]["value"] == 12
    assert latest["operating_margin"]["value"] == 0.3
    assert latest["free_cash_flow"]["value"] == 27
    assert latest["owner_earnings"]["value"] == 25
    assert latest["roe_basis"] == "average equity"
    assert record["currency"] == "INR"


def test_non_inr_statement_currency_is_named():
    record = normalize_india(_statements(), "INFY.NS", "Infosys", "USD")
    assert record["currency"] == "USD"
    assert record["years"][-1]["revenue"]["unit"] == "USD"
    assert "other than INR" in record["statement_note"]


def test_missing_lines_stay_gaps():
    statements = _statements()
    statements["cashflow"]["Depreciation And Amortization"] = {}
    record = enrich(normalize_india(statements, "TCS.BO", "TCS"))
    assert "owner_earnings" not in record["years"][-1]
    assert any("owner earnings" in gap for gap in record["gaps"])
    assert record["ticker"] == "TCS.BO"
