import json

from llm import (
    DEFAULT_MODEL,
    MAX_OUTPUT_TOKENS,
    _first_missing,
    narrate,
    normalize_verdict,
)
from service import host_failure_text


def _review():
    steps = []
    for number, step_id in enumerate(
        ("circle", "business", "moat", "numbers", "management", "price", "what_breaks", "temperament"),
        start=1,
    ):
        steps.append({"id": step_id, "n": number, "assessment": f"draft {step_id}"})
    return {
        "mode": "sample",
        "mode_label": "Deterministic sample",
        "mode_note": "draft",
        "model": None,
        "verdict": "wait for price",
        "known": ["Revenue is known."],
        "unknown": ["The moat is not known."],
        "next_question": "How does it get paid?",
        "steps": steps,
    }


def _good():
    return {
        "verdict": "Too Hard",
        "steps": [
            {"id": "circle", "assessment": "You decide the circle."},
            {"id": "business", "assessment": "Customers pay for the product."},
        ],
        "known": ["Three years of revenue."],
        "unknown": ["Candor."],
        "next_question": "What would still be true in ten years?",
    }


def _claude(body):
    return {"ANTHROPIC_API_KEY": "secret-key-1234"}, lambda url, headers, payload: body


def test_fenced_json_with_a_trailing_brace_is_kept():
    raw = "Here is the checklist.\n```json\n" + json.dumps(_good()) + "\n```\nA trailing brace } should not be part of the object."

    def post(url, headers, payload):
        return {"content": [{"type": "text", "text": raw}], "stop_reason": "end_turn"}

    review = narrate(_review(), {"ticker": "AAPL", "years": []}, {"ANTHROPIC_API_KEY": "secret-key-1234"}, post)
    assert review["mode"] == "llm"
    assert review["steps"][0]["assessment"] == "You decide the circle."
    assert review["verdict"] == "wait for price"
    assert "ValueError" not in review["mode_note"]


def test_shared_advice_phrase_drops_one_step_and_keeps_the_other():
    """Both providers used to reject the whole reply when any sentence contained a banned phrase."""
    payload = {
        "steps": [
            {
                "id": "circle",
                "assessment": "The price target is already on the page, so this is not a buy now.",
            },
            {"id": "business", "assessment": "Customers pay for the product."},
        ]
    }

    def anthropic(url, headers, payload_sent):
        return {"content": [{"type": "text", "text": json.dumps(payload)}]}

    def gemini(url, headers, payload_sent):
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]}

    claude = narrate(_review(), {"ticker": "AAPL", "years": []}, {"ANTHROPIC_API_KEY": "secret-key-1234"}, anthropic)
    gemini_review = narrate(
        _review(),
        {"ticker": "AAPL", "years": []},
        {"CHAT_PROVIDER": "gemini", "GEMINI_API_KEY": "gemini-secret-9999"},
        gemini,
    )
    for review in (claude, gemini_review):
        assert review["mode"] == "llm"
        assert review["steps"][0]["assessment"] == "draft circle"
        assert review["steps"][1]["assessment"] == "Customers pay for the product."
        assert review["verdict"] == "wait for price"


def test_gemini_skips_thought_parts_and_reads_later_text_parts():
    def post(url, headers, payload):
        config = payload["generationConfig"]
        assert config["maxOutputTokens"] == MAX_OUTPUT_TOKENS
        assert config["responseMimeType"] == "application/json"
        assert config["responseSchema"]["required"] == ["steps", "known", "unknown", "next_question"]
        assert config["thinkingConfig"] == {"thinkingLevel": "LOW"}
        assert "gemini-secret-9999" not in str(payload)
        return {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {"thought": True, "text": "The price target is something I should not write."},
                            {"text": "Not the object."},
                            {"text": json.dumps(_good())},
                        ]
                    },
                }
            ]
        }

    review = narrate(
        _review(),
        {"ticker": "AAPL", "currency": "INR", "years": []},
        {"CHAT_PROVIDER": "gemini", "GEMINI_API_KEY": "gemini-secret-9999"},
        post,
    )
    assert review["mode"] == "llm"
    assert review["steps"][1]["assessment"] == "Customers pay for the product."
    assert review["verdict"] == "wait for price"


def test_gemini_truncation_is_named_and_one_repair_can_save_it():
    calls = {"n": 0}

    def post(url, headers, payload):
        calls["n"] += 1
        if calls["n"] == 1:
            return {
                "candidates": [
                    {
                        "finishReason": "MAX_TOKENS",
                        "content": {"parts": [{"text": '{"steps":[{"id":"circle","assessment":"The circle'}]},
                    }
                ]
            }
        user = json.loads(payload["contents"][0]["parts"][0]["text"])
        assert "MAX_TOKENS" in user["repair"]
        return {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(_good())}]}}]}

    review = narrate(
        _review(),
        {"ticker": "AAPL", "years": []},
        {"CHAT_PROVIDER": "gemini", "GEMINI_API_KEY": "gemini-secret-9999"},
        post,
    )
    assert calls["n"] == 2
    assert review["mode"] == "llm"
    assert review["steps"][0]["assessment"] == "You decide the circle."


def test_gemini_truncation_that_survives_the_retry_names_the_provider(capsys):
    def post(url, headers, payload):
        return {
            "candidates": [
                {
                    "finishReason": "MAX_TOKENS",
                    "content": {"parts": [{"text": '{"steps":[{"id":"circle","assessment":"cut off'}]},
                }
            ]
        }

    env = {"CHAT_PROVIDER": "gemini", "GEMINI_API_KEY": "gemini-secret-9999"}
    review = narrate(_review(), {"ticker": "AAPL", "years": []}, env, post)
    assert review["mode"] == "sample"
    assert review["steps"][0]["assessment"] == "draft circle"
    assert review["mode_note"].startswith("Gemini: reply truncated (MAX_TOKENS)")
    assert "ValueError" not in review["mode_note"]
    logged = capsys.readouterr().err
    assert "Gemini" in logged
    assert "MAX_TOKENS" in logged
    assert "gemini-secret-9999" not in logged
    assert "gemini-secret-9999" not in review["mode_note"]


def test_anthropic_tool_use_ignores_thinking_blocks():
    def post(url, headers, payload):
        assert payload["max_tokens"] == MAX_OUTPUT_TOKENS
        assert payload["model"] == "claude-sonnet-4-5"
        assert payload["tool_choice"] == {"type": "auto"}
        assert payload["tools"][0]["strict"] is True
        schema = payload["tools"][0]["input_schema"]
        assert schema["additionalProperties"] is False
        assert schema["properties"]["steps"]["items"]["additionalProperties"] is False
        assert schema["required"] == ["steps", "known", "unknown", "next_question"]
        assert headers["anthropic-version"] == "2023-06-01"
        assert "secret-key-1234" not in str(payload)
        return {
            "stop_reason": "tool_use",
            "content": [
                {"type": "thinking", "thinking": "secret-key-1234 buy now"},
                {"type": "tool_use", "name": "buffett_checklist", "input": _good()},
            ],
            "usage": {"input_tokens": 4, "output_tokens": 5},
        }

    review = narrate(_review(), {"ticker": "AAPL", "years": []}, {"ANTHROPIC_API_KEY": "secret-key-1234"}, post)
    assert review["mode"] == "llm"
    assert review["steps"][0]["assessment"] == "You decide the circle."
    assert review["verdict"] == "wait for price"


def test_schema_mismatch_is_normalized_and_the_verdict_stays_computed():
    odd = {
        "verdict": "Too Hard",
        "steps": {"circle": 12, "business": {"assessment": "A shop."}},
        "known": ["One line."],
        "unknown": [3],
        "next_question": 7,
    }

    def post(url, headers, payload):
        return {"content": [{"type": "text", "text": json.dumps(odd)}]}

    review = narrate(_review(), {"ticker": "AAPL", "years": []}, {"ANTHROPIC_API_KEY": "secret-key-1234"}, post)
    assert review["mode"] == "llm"
    assert review["verdict"] == "wait for price"
    assert normalize_verdict("Too Hard") == "too hard"
    assert normalize_verdict("wait_for_price") == "wait for price"
    assert normalize_verdict(12) is None
    assert review["steps"][0]["assessment"] == "12"
    assert review["steps"][1]["assessment"] == "A shop."
    assert review["unknown"] == ["3"]
    assert review["next_question"] == "7"


def test_missing_step_is_named_when_nothing_usable_came_back(capsys):
    def post(url, headers, payload):
        return {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {"steps": [{"id": "nope", "assessment": "hello"}], "known": ["x"], "next_question": "y"}
                    ),
                }
            ]
        }

    env = {"ANTHROPIC_API_KEY": "secret-key-1234"}
    review = narrate(_review(), {"ticker": "AAPL", "years": []}, env, post)
    assert review["mode"] == "sample"
    assert review["mode_note"].startswith("Claude: missing step 1")
    assert review["steps"][0]["assessment"] == "draft circle"
    assert "secret-key-1234" not in capsys.readouterr().err
    filled = {step["id"]: "kept" for step in _review()["steps"][:4]}
    assert _first_missing(_review(), filled) == 5


def test_env_model_is_sent_with_an_auto_tool_choice():
    seen = {}

    def post(url, headers, payload):
        seen["model"] = payload["model"]
        seen["choice"] = payload["tool_choice"]
        seen["schema"] = json.dumps(payload["tools"][0]["input_schema"])
        assert "oneOf" not in seen["schema"]
        assert "anyOf" not in seen["schema"]
        assert "allOf" not in seen["schema"]
        assert "secret-key-1234" not in str(payload)
        return {
            "stop_reason": "tool_use",
            "content": [{"type": "tool_use", "name": "buffett_checklist", "input": _good()}],
        }

    env = {"ANTHROPIC_API_KEY": "secret-key-1234", "ANTHROPIC_MODEL": "claude-sonnet-5-5"}
    review = narrate(_review(), {"ticker": "AAPL", "years": []}, env, post)
    assert seen["model"] == "claude-sonnet-5-5"
    assert seen["choice"] == {"type": "auto"}
    assert review["model"] == "claude-sonnet-5-5"
    assert review["mode"] == "llm"
    assert DEFAULT_MODEL == "claude-sonnet-4-5"


def test_anthropic_error_type_and_message_reach_the_page(capsys):
    body = json.dumps(
        {
            "type": "error",
            "error": {
                "type": "invalid_request_error",
                "message": 'tool_choice: type "tool" is not supported for this model. secret-key-1234',
            },
        }
    )
    text = host_failure_text(400, body)
    assert text.startswith("HTTP 400 invalid_request_error:")
    assert 'type "tool" is not supported' in text
    assert host_failure_text(400, "not json") == "HTTP 400"
    assert host_failure_text(503, '{"error":{"message":"overloaded"}}') == "HTTP 503: overloaded"

    def post(url, headers, payload):
        raise RuntimeError(text)

    env = {"ANTHROPIC_API_KEY": "secret-key-1234", "ANTHROPIC_MODEL": "claude-sonnet-5-5"}
    review = narrate(_review(), {"ticker": "AAPL", "years": []}, env, post)
    assert review["mode"] == "sample"
    assert "invalid_request_error" in review["mode_note"]
    assert "not supported" in review["mode_note"]
    assert "secret-key-1234" not in review["mode_note"]
    logged = capsys.readouterr().err
    assert "invalid_request_error" in logged
    assert "secret-key-1234" not in logged


def test_a_key_inside_a_bad_reply_is_redacted_in_the_console(capsys):
    def post(url, headers, payload):
        return {"content": [{"type": "text", "text": "no checklist here secret-key-1234"}], "stop_reason": "end_turn"}

    env = {"ANTHROPIC_API_KEY": "secret-key-1234"}
    review = narrate(_review(), {"ticker": "AAPL", "years": []}, env, post)
    assert review["mode"] == "sample"
    assert "secret-key-1234" not in review["mode_note"]
    assert "secret-key-1234" not in capsys.readouterr().err
    assert review["mode_note"].startswith("Claude:")
