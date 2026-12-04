from llm import narrate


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
