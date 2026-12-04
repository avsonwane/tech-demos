from checklist import VERDICTS
from service import analyze


def test_cached_samples_keep_currency_and_checklist_shape():
    expected = {
        "AAPL": ("US", "USD", "sec-edgar"),
        "ASIANPAINT.NS": ("IN", "INR", "yahoo-finance"),
    }
    for ticker, (market, currency, source) in expected.items():
        result = analyze(ticker, "auto", True, env={})
        fund = result["fundamentals"]
        review = result["review"]
        assert result["origin"] == "cached-sample"
        assert result["market"] == market
        assert fund["currency"] == currency
        assert fund["statement_source"] == source
        assert len(fund["years"]) >= 3
        assert fund["years"][-1]["revenue"]["value"] > 0
        assert review["verdict"] in VERDICTS
        assert review["margin_of_safety"]["status"] == "comparable"
        assert review["margin_of_safety"]["gap_to_low"] is not None
        assert len(review["steps"]) == 8
        assert review["mode"] == "sample"
        assert "not investment advice" in review["disclaimer"].lower()
        assert "sample" in result["origin_note"].lower() or "cached" in result["origin_note"].lower()
    apple = analyze("AAPL", "auto", True, env={})
    asian = analyze("ASIANPAINT.NS", "auto", True, env={})
    assert apple["review"]["verdict"] == "wait for price"
    assert apple["review"]["intrinsic_value_range"]["low"] == 91.82
    assert apple["review"]["intrinsic_value_range"]["high"] == 137.73
    assert asian["review"]["verdict"] == "wait for price"
    assert asian["review"]["intrinsic_value_range"]["low"] == 561.26
    assert asian["review"]["intrinsic_value_range"]["high"] == 841.9
    assert asian["price"]["value"] == 2608.0
