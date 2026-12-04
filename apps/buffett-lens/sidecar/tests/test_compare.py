import json

from service import compare

_CLAUDE = json.dumps(
    {
        "steps": [{"id": "circle", "assessment": "Claude writes the circle in its own words."}],
        "known": ["Revenue is on the page."],
        "next_question": "How does it get paid?",
    }
)


def test_compare_keeps_one_side_when_the_other_errors():
    seen = []

    def post(url, headers, payload):
        seen.append(url)
        if "generativelanguage" in url:
            raise RuntimeError("HTTP 503 from the model host")
        assert headers["x-api-key"] == "secret-key-1234"
        assert "secret-key-1234" not in str(payload)
        assert "gemini-secret-9999" not in str(payload)
        return {
            "content": [{"type": "text", "text": _CLAUDE}],
            "usage": {"input_tokens": 11, "output_tokens": 22},
        }

    env = {
        "CHAT_PROVIDER": "gemini",
        "ANTHROPIC_API_KEY": "secret-key-1234",
        "GEMINI_API_KEY": "gemini-secret-9999",
    }
    result = compare("AAPL", "US", True, env, http_post=post)
    shared = result["shared"]
    claude = result["anthropic"]
    gemini = result["gemini"]
    assert claude["ok"] is True
    assert gemini["ok"] is False
    assert gemini["review"] is None
    assert "503" in gemini["error"]
    assert "gemini-secret-9999" not in gemini["error"]
    assert "secret-key-1234" not in gemini["error"]
    assert claude["usage"]["input_tokens"] == 11
    assert claude["usage"]["output_tokens"] == 22
    assert isinstance(claude["latency_ms"], int)
    assert isinstance(gemini["latency_ms"], int)
    assert claude["review"]["verdict"] == shared["verdict"]
    assert claude["review"]["intrinsic_value_range"] == shared["intrinsic_value_range"]
    assert claude["review"]["margin_of_safety"] == shared["margin_of_safety"]
    assert result["verdict_comparison"]["differs"] is False
    assert result["verdict_comparison"]["shared"] == shared["verdict"]
    assert any("anthropic.com" in url for url in seen)
    assert any("generativelanguage" in url for url in seen)
    assert shared["verdict"] in {"worth studying", "wait for price", "too hard"}
