from checklist import STEP_ORDER, VERDICTS, build_review
from india import normalize_india
from ratios import enrich


def _series(rows):
    return {period: value for period, value in rows}


def _company(revenues, debt=10, depreciation=5):
    years = [2022, 2023, 2024]
    income_revenue = {}
    operating = {}
    net = {}
    shares = {}
    pretax = {}
    tax = {}
    equity = {}
    debt_row = {}
    cash = {}
    cfo = {}
    capex = {}
    da = {}
    for index, fy in enumerate(years):
        period = f"{fy}-09-30"
        revenue = revenues[index]
        income_revenue[period] = revenue
        operating[period] = revenue * 0.3
        net[period] = revenue * 0.2
        shares[period] = 10 - index * 0.2
        pretax[period] = revenue * 0.25
        tax[period] = revenue * 0.05
        equity[period] = 80 + index * 10
        debt_row[period] = debt
        cash[period] = 20
        cfo[period] = 30
        capex[period] = -4
        if depreciation is not None:
            da[period] = depreciation
    statements = {
        "income": {
            "Total Revenue": income_revenue,
            "Operating Income": operating,
            "Net Income": net,
            "Diluted Average Shares": shares,
            "Pretax Income": pretax,
            "Tax Provision": tax,
        },
        "balance": {
            "Stockholders Equity": equity,
            "Total Debt": debt_row,
            "Cash And Cash Equivalents": cash,
        },
        "cashflow": {
            "Operating Cash Flow": cfo,
            "Capital Expenditure": capex,
            "Depreciation And Amortization": da,
        },
    }
    record = enrich(normalize_india(statements, "STUDY.NS", "Study Co", "USD"))
    record["market"] = "US"
    record["currency"] = "USD"
    return record


def _price(value):
    return {
        "value": value,
        "currency": "USD",
        "provider": "yahoo",
        "provider_label": "Yahoo Finance",
        "as_of": "2026-12-04T00:00:00+00:00",
        "note": "",
    }


def _assert_shape(review):
    assert review["verdict"] in VERDICTS
    assert isinstance(review["known"], list) and review["known"]
    assert isinstance(review["unknown"], list) and review["unknown"]
    assert isinstance(review["next_question"], str) and review["next_question"]
    assert "not investment advice" in review["disclaimer"].lower()
    assert "price_target" not in review
    band = review["intrinsic_value_range"]
    assert set(("low", "high", "currency", "per", "method")).issubset(band)
    margin = review["margin_of_safety"]
    assert "framing" in margin
    assert "buy" not in review["verdict"]
    assert [step["id"] for step in review["steps"]] == [step_id for step_id, _title in STEP_ORDER]
    for step in review["steps"]:
        assert step["assessment"]
        assert step["letters"]
        for letter in step["letters"]:
            assert isinstance(letter["year"], int)
            assert letter["paraphrase"]
            assert not letter["paraphrase"].startswith('"')
            assert "url" in letter


def test_worth_studying_when_price_is_well_under_the_band():
    review = build_review(_company([100, 110, 120]), _price(5))
    _assert_shape(review)
    assert review["verdict"] == "worth studying"
    assert review["intrinsic_value_range"]["low"] < review["intrinsic_value_range"]["high"]
    assert review["margin_of_safety"]["gap_to_low"] >= 0.25


def test_wait_for_price_when_the_cushion_is_missing():
    review = build_review(_company([100, 110, 120]), _price(500))
    _assert_shape(review)
    assert review["verdict"] == "wait for price"


def test_too_hard_when_the_record_or_the_balance_sheet_fails():
    short = _company([100, 110, 120])
    short["years"] = short["years"][-1:]
    short_review = build_review(short, _price(1))
    _assert_shape(short_review)
    assert short_review["verdict"] == "too hard"

    levered = build_review(_company([100, 110, 120], debt=400), _price(1))
    _assert_shape(levered)
    assert levered["verdict"] == "too hard"

    broken = build_review(_company([100, 110, 50]), _price(1))
    assert broken["verdict"] == "too hard"

    blank = build_review(_company([100, 110, 120], depreciation=None), _price(1))
    _assert_shape(blank)
    assert blank["verdict"] == "too hard"
    assert blank["intrinsic_value_range"]["low"] is None
