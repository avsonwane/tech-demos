import pytest

from prices import fetch_breeze, fetch_fyers, fetch_kite, price_for
from redact import redact


def _yahoo(ticker):
    return (111.0, "INR" if ticker.endswith(".NS") or ticker.endswith(".BO") else "USD")


def test_yahoo_is_the_default_and_us_ignores_the_india_provider():
    seen = {}

    def http_get(url, headers, body=None):
        seen["called"] = True
        return {}

    quote = price_for("INFY.NS", "IN", {}, _yahoo, http_get)
    assert quote["provider"] == "yahoo"
    assert quote["value"] == 111.0
    assert quote["currency"] == "INR"
    assert "called" not in seen

    env = {
        "INDIA_PRICE_PROVIDER": "kite",
        "KITE_API_KEY": "kite-key-1234",
        "KITE_ACCESS_TOKEN": "kite-token-1234",
    }
    us = price_for("AAPL", "US", env, _yahoo, http_get)
    assert us["provider"] == "yahoo"
    assert us["currency"] == "USD"
    assert "called" not in seen


def test_missing_broker_credentials_fall_back_without_calling():
    def http_get(url, headers, body=None):
        raise AssertionError("broker HTTP should not run")

    quote = price_for("INFY.NS", "IN", {"INDIA_PRICE_PROVIDER": "fyers"}, _yahoo, http_get)
    assert quote["provider"] == "yahoo"
    assert "Fyers" in quote["note"]
    assert "missing" in quote["note"]


def test_fyers_kite_and_breeze_are_used_when_configured():
    def fyers_http(url, headers, body=None):
        assert "INFY-EQ" in url
        assert headers["Authorization"] == "app-id-1234:access-token-1234"
        return {"s": "ok", "d": [{"n": "NSE:INFY-EQ", "s": "ok", "v": {"lp": 1500.5}}]}

    fyers = price_for(
        "INFY.NS",
        "IN",
        {
            "INDIA_PRICE_PROVIDER": "fyers",
            "FYERS_APP_ID": "app-id-1234",
            "FYERS_ACCESS_TOKEN": "access-token-1234",
        },
        _yahoo,
        fyers_http,
    )
    assert fyers["provider"] == "fyers"
    assert fyers["provider_label"] == "Fyers"
    assert fyers["value"] == 1500.5

    def kite_http(url, headers, body=None):
        assert "INFY" in url
        assert headers["X-Kite-Version"] == "3"
        assert headers["Authorization"] == "token kite-key-1234:kite-token-1234"
        return {"status": "success", "data": {"NSE:INFY": {"last_price": 1480}}}

    kite = price_for(
        "INFY.NS",
        "IN",
        {
            "INDIA_PRICE_PROVIDER": "kite",
            "KITE_API_KEY": "kite-key-1234",
            "KITE_ACCESS_TOKEN": "kite-token-1234",
        },
        _yahoo,
        kite_http,
    )
    assert kite["provider"] == "kite"
    assert kite["value"] == 1480

    def breeze_http(url, headers, body=None):
        assert url.endswith("/quotes")
        assert "RELIND" in body
        assert "kite-token-1234" not in headers["X-SessionToken"]
        assert headers["X-AppKey"] == "breeze-key-1234"
        return {"Success": [{"ltp": 2460.25}], "Status": 200, "Error": None}

    breeze = price_for(
        "RELIANCE.NS",
        "IN",
        {
            "INDIA_PRICE_PROVIDER": "breeze",
            "BREEZE_API_KEY": "breeze-key-1234",
            "BREEZE_API_SECRET": "breeze-secret-1234",
            "BREEZE_SESSION_TOKEN": "session-token-1234",
            "BREEZE_USER_ID": "AB1234",
            "BREEZE_STOCK_CODES": "RELIANCE:RELIND",
        },
        _yahoo,
        breeze_http,
    )
    assert breeze["provider"] == "breeze"
    assert breeze["value"] == 2460.25


def test_bse_does_not_call_breeze_and_errors_redact_the_token():
    def http_get(url, headers, body=None):
        raise AssertionError("BSE should not call Breeze")

    quote = price_for(
        "TCS.BO",
        "IN",
        {
            "INDIA_PRICE_PROVIDER": "breeze",
            "BREEZE_API_KEY": "breeze-key-1234",
            "BREEZE_API_SECRET": "breeze-secret-1234",
            "BREEZE_SESSION_TOKEN": "session-token-1234",
            "BREEZE_USER_ID": "AB1234",
        },
        _yahoo,
        http_get,
    )
    assert quote["provider"] == "yahoo"
    assert "session-token-1234" not in quote["note"]
    assert "Breeze" in quote["note"]

    def boom(url, headers, body=None):
        raise RuntimeError("rejected session-token-1234 for kite-token-9999")

    failed = price_for(
        "INFY.NS",
        "IN",
        {
            "INDIA_PRICE_PROVIDER": "kite",
            "KITE_API_KEY": "kite-key-1234",
            "KITE_ACCESS_TOKEN": "kite-token-9999",
        },
        _yahoo,
        boom,
    )
    assert failed["provider"] == "yahoo"
    assert "kite-token-9999" not in failed["note"]
    assert "[redacted]" in failed["note"]
    assert redact("token kite-token-9999", {"KITE_ACCESS_TOKEN": "kite-token-9999"}) == "token [redacted]"


def test_fetch_helpers_raise_on_empty_payloads():
    with pytest.raises(Exception):
        fetch_fyers("INFY.NS", {"FYERS_APP_ID": "a", "FYERS_ACCESS_TOKEN": "b"}, lambda *args, **kwargs: {"s": "error"})
    with pytest.raises(Exception):
        fetch_kite("INFY.NS", {"KITE_API_KEY": "a", "KITE_ACCESS_TOKEN": "b"}, lambda *args, **kwargs: {"status": "error"})
    with pytest.raises(Exception):
        fetch_breeze(
            "TCS.BO",
            {
                "BREEZE_API_KEY": "a",
                "BREEZE_API_SECRET": "b",
                "BREEZE_SESSION_TOKEN": "c",
                "BREEZE_USER_ID": "d",
            },
            lambda *args, **kwargs: {},
        )
