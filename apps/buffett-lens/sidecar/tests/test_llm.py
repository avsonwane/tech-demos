import json

from llm import DEFAULT_GEMINI_MODEL, GEMINI_FLASH_MODEL, narrate


def _review():
    return {
        "mode": "sample",
        "mode_label": "Deterministic sample",
        "mode_note": "draft",
        "model": None,
        "verdict": "wait for price",
        "known": ["Revenue is known."],
        "unknown": ["The moat is not known."],
        "next_question": "How does it get paid?",
        "steps": [
            {"id": "circle", "assessment": "draft circle"},
            {"id": "business", "assessment": "draft business"},
            {"id": "moat", "assessment": "draft moat"},
            {"id": "numbers", "assessment": "draft numbers"},
            {"id": "management", "assessment": "draft management"},
            {"id": "price", "assessment": "draft price"},
            {"id": "what_breaks", "assessment": "draft breaks"},
            {"id": "temperament", "assessment": "draft temperament"},
        ],
    }


def test_missing_key_stays_on_the_sample():
    review = narrate(_review(), {"ticker": "AAPL"}, {}, post=lambda *args: (_ for _ in ()).throw(AssertionError("called")))
    assert review["mode"] == "sample"
    assert review["verdict"] == "wait for price"
    assert "ANTHROPIC_API_KEY" in review["mode_note"]


def test_model_prose_cannot_change_the_verdict_or_leak_the_key():
    def post(url, headers, payload):
        assert headers["x-api-key"] == "secret-key-1234"
        assert "secret-key-1234" not in str(payload)
        return {
            "content": [
                {
                    "type": "text",
                    "text": '{"steps":[{"id":"circle","assessment":"You have to decide the circle."}],"known":["Three years of revenue."],"unknown":["Candor."],"next_question":"What would still be true in ten years?"}',
                }
            ]
        }

    review = narrate(_review(), {"ticker": "AAPL", "years": []}, {"ANTHROPIC_API_KEY": "secret-key-1234"}, post)
    assert review["mode"] == "llm"
    assert review["verdict"] == "wait for price"
    assert review["steps"][0]["assessment"] == "You have to decide the circle."
    assert review["steps"][1]["assessment"] == "draft business"
    assert "secret-key-1234" not in review["mode_note"]


def test_advice_from_the_model_is_dropped():
    def post(url, headers, payload):
        return {"content": [{"type": "text", "text": "You should buy this now."}]}

    review = narrate(_review(), {"ticker": "AAPL"}, {"ANTHROPIC_API_KEY": "secret-key-1234"}, post)
    assert review["mode"] == "sample"
    assert review["steps"][0]["assessment"] == "draft circle"
    assert "secret-key-1234" not in review["mode_note"]


_CHECKLIST = json.dumps(
    {
        "steps": [{"id": "circle", "assessment": "You have to decide the circle."}],
        "known": ["Three years of revenue."],
        "unknown": ["Candor."],
        "next_question": "What would still be true in ten years?",
    }
)


def test_default_provider_stays_anthropic_when_a_gemini_key_is_also_set():
    seen = {}

    def post(url, headers, payload):
        seen["url"] = url
        seen["header"] = headers.get("x-api-key")
        return {"content": [{"type": "text", "text": _CHECKLIST}], "usage": {"input_tokens": 3, "output_tokens": 4}}

    env = {
        "ANTHROPIC_API_KEY": "secret-key-1234",
        "GEMINI_API_KEY": "gemini-secret-9999",
    }
    review = narrate(_review(), {"ticker": "AAPL", "years": []}, env, post)
    assert "anthropic.com" in seen["url"]
    assert seen["header"] == "secret-key-1234"
    assert "gemini-secret-9999" not in str(seen)
    assert review["mode"] == "llm"
    assert review["mode_label"] == "Claude"
    assert review["verdict"] == "wait for price"


def test_gemini_provider_uses_the_gemini_endpoint_and_the_pro_model():
    seen = {}

    def post(url, headers, payload):
        seen["url"] = url
        seen["header"] = headers.get("x-goog-api-key")
        seen["system"] = payload["systemInstruction"]["parts"][0]["text"]
        assert "x-api-key" not in headers
        assert "gemini-secret-9999" not in str(payload)
        return {
            "candidates": [{"content": {"parts": [{"text": _CHECKLIST}]}}],
            "usageMetadata": {"promptTokenCount": 8, "candidatesTokenCount": 9, "totalTokenCount": 17},
        }

    env = {"CHAT_PROVIDER": "gemini", "GEMINI_API_KEY": "gemini-secret-9999"}
    review = narrate(_review(), {"ticker": "AAPL", "currency": "INR", "years": []}, env, post)
    assert DEFAULT_GEMINI_MODEL in seen["url"]
    assert "generativelanguage.googleapis.com" in seen["url"]
    assert seen["header"] == "gemini-secret-9999"
    assert "crore" in seen["system"]
    assert review["mode_label"] == "Gemini"
    assert review["model"] == DEFAULT_GEMINI_MODEL
    assert review["verdict"] == "wait for price"
    assert GEMINI_FLASH_MODEL != DEFAULT_GEMINI_MODEL


def test_gemini_model_override_and_inr_instruction():
    seen = {}

    def post(url, headers, payload):
        seen["url"] = url
        seen["system"] = payload["systemInstruction"]["parts"][0]["text"]
        seen["user"] = payload["contents"][0]["parts"][0]["text"]
        return {"candidates": [{"content": {"parts": [{"text": _CHECKLIST}]}}]}

    env = {
        "CHAT_PROVIDER": "gemini",
        "GEMINI_API_KEY": "gemini-secret-9999",
        "GEMINI_CHAT_MODEL": GEMINI_FLASH_MODEL,
    }
    narrate(_review(), {"ticker": "ASIANPAINT.NS", "currency": "INR", "years": []}, env, post)
    assert GEMINI_FLASH_MODEL in seen["url"]
    assert "lakh" in seen["system"]
    assert "crore" in seen["user"]
    assert "gemini-secret-9999" not in seen["user"]
