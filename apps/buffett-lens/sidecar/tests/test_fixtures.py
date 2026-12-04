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
        assert len(review["steps"]) == 8
        assert review["mode"] == "sample"
        assert "not investment advice" in review["disclaimer"].lower()
        assert "sample" in result["origin_note"].lower() or "cached" in result["origin_note"].lower()
