from money import format_amount, format_inr, group_indian


def test_indian_digit_grouping():
    assert group_indian(123456789) == "12,34,56,789"
    assert group_indian(12345) == "12,345"
    assert group_indian(999) == "999"


def test_lakh_crore_and_small_inr_amounts():
    assert format_inr(1e5) == "₹1 lakh"
    assert format_inr(1e7) == "₹1 crore"
    assert format_inr(2.5e12) == "₹2.5 lakh crore"
    assert format_inr(12345 * 1e7) == "₹12,345 crore"
    assert format_inr(4.5e12) == "₹4.5 lakh crore"
    assert format_inr(-1e7) == "-₹1 crore"
    assert format_inr(-150000) == "-₹1.5 lakh"
    assert format_inr(2608) == "₹2,608.00"
    assert format_inr(12.5) == "₹12.50"
    assert format_inr(0) == "₹0.00"


def test_usd_keeps_million_and_billion():
    assert format_amount(1e9, "USD") == "USD 1.0B"
    assert format_amount(1.5e6, "USD") == "USD 1.5M"
    assert format_amount(91.82, "USD") == "USD 91.82"
    assert "crore" not in format_amount(2.5e12, "USD")
    assert format_amount(2.5e12, "INR") == "₹2.5 lakh crore"
