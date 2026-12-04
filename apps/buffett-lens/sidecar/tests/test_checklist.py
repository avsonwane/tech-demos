from checklist import STEP_ORDER, VERDICTS, build_review
from records import LISTED_SHARE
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
        "share_basis": LISTED_SHARE,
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


def _usd_band_of_ten_to_fifteen():
    record = _company([100, 110, 120])
    for year in record["years"]:
        year["roe"]["value"] = 0.15
        year["owner_earnings_per_share"]["value"] = 1.0
    return record


def test_inr_quote_against_a_usd_band_withholds_verdict_and_margin():
    quote = _price(100)
    quote["currency"] = "INR"
    review = build_review(_usd_band_of_ten_to_fifteen(), quote)
    band = review["intrinsic_value_range"]
    margin = review["margin_of_safety"]
    assert band["low"] == 10
    assert band["high"] == 15
    assert band["currency"] == "USD"
    assert margin["price"] == 100
    assert margin["price_currency"] == "INR"
    assert margin["band_currency"] == "USD"
    assert margin["gap_to_low"] is None
    assert margin["status"] == "not comparable"
    assert review["verdict"] is None
    assert review["verdict_reason"] == "Quote is in INR, valuation is in USD — verdict withheld"
    assert margin["framing"] == review["verdict_reason"]


def test_matching_currency_and_share_basis_still_produces_a_verdict():
    review = build_review(_company([100, 110, 120]), _price(500))
    margin = review["margin_of_safety"]
    assert review["intrinsic_value_range"]["currency"] == "USD"
    assert margin["currency"] == "USD"
    assert margin["status"] == "comparable"
    assert margin["gap_to_low"] is not None
    assert review["verdict"] == "wait for price"


def test_inr_checklist_writes_crore_not_million_or_billion():
    record = _company([1e11, 1.1e11, 1.2e11])
    record["currency"] = "INR"
    price = _price(500)
    price["currency"] = "INR"
    review = build_review(record, price)
    text = " ".join(review["known"] + [step["assessment"] for step in review["steps"]])
    assert "crore" in text or "lakh" in text
    assert "billion" not in text.lower()
    assert "million" not in text.lower()
    assert review["verdict"] in {"worth studying", "wait for price", "too hard"}


def test_share_basis_mismatch_withholds_verdict_and_margin():
    quote = _price(100)
    quote["share_basis"] = "adr"
    review = build_review(_company([100, 110, 120]), quote)
    margin = review["margin_of_safety"]
    assert review["intrinsic_value_range"]["currency"] == "USD"
    assert quote["currency"] == "USD"
    assert review["intrinsic_value_range"]["share_basis"] == LISTED_SHARE
    assert margin["gap_to_low"] is None
    assert margin["status"] == "not comparable"
    assert review["verdict"] is None
    assert "share basis" in review["verdict_reason"].lower()
    assert review["verdict_reason"].endswith("verdict withheld")
    assert margin["price"] == 100
