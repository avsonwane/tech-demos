"""Optional Claude narration. Figures, the range, and the verdict stay computed."""

from __future__ import annotations

import json

from redact import env_get, redact

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-4-5"
FORBIDDEN = (
    "buy now",
    "sell now",
    "you should buy",
    "you should sell",
    "strong buy",
    "price target is",
)

SYSTEM = """You are an investing tutor who reasons the way Warren Buffett explained things in his public Berkshire letters. You are not Warren Buffett and you do not know what he would buy today.

Write plain sentences a smart 14-year-old would follow. Use only the figures in the user message. Do not invent numbers, quotes, or letter years. The app already attached letter paraphrases; do not add quotations.

Return JSON only, with this shape:
{"steps":[{"id":"circle","assessment":"..."},{"id":"business","assessment":"..."},{"id":"moat","assessment":"..."},{"id":"numbers","assessment":"..."},{"id":"management","assessment":"..."},{"id":"price","assessment":"..."},{"id":"what_breaks","assessment":"..."},{"id":"temperament","assessment":"..."}],"known":["..."],"unknown":["..."],"next_question":"..."}

Do not include a verdict, a price target, or a buy or sell. The app already decided the verdict and the value range. Describe the margin of safety as a gap, not as advice."""


def _forbidden(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in FORBIDDEN)


def _parse(raw: str) -> dict | None:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        text = text.rsplit("```", 1)[0]
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict):
        return None
    return parsed


def narrate(review: dict, record: dict, env: dict, post) -> dict:
    key = env_get(env, "ANTHROPIC_API_KEY")
    if not key:
        review["mode"] = "sample"
        review["mode_label"] = "Deterministic sample"
        review["mode_note"] = (
            "No ANTHROPIC_API_KEY is set. This checklist is computed from the figures. It is not a model reply."
        )
        review["model"] = None
        return review

    model = env_get(env, "ANTHROPIC_MODEL") or DEFAULT_MODEL
    payload = {
        "model": model,
        "max_tokens": 2500,
        "system": SYSTEM,
        "messages": [
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "company": {
                            "ticker": record.get("ticker"),
                            "name": record.get("name"),
                            "market": record.get("market"),
                            "currency": record.get("currency"),
                            "statement_label": record.get("statement_label"),
                        },
                        "years": record.get("years"),
                        "gaps": record.get("gaps"),
                        "computed_verdict": review.get("verdict"),
                        "computed_range": review.get("intrinsic_value_range"),
                        "computed_margin": review.get("margin_of_safety"),
                        "draft_steps": [
                            {"id": step["id"], "assessment": step["assessment"]} for step in review["steps"]
                        ],
                    },
                    default=str,
                ),
            }
        ],
    }
    try:
        data = post(
            ANTHROPIC_URL,
            {
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            payload,
        )
        blocks = data.get("content") if isinstance(data, dict) else None
        texts = []
        for block in blocks or []:
            if isinstance(block, dict) and block.get("type") == "text":
                texts.append(str(block.get("text") or ""))
        raw = "\n".join(texts)
        if _forbidden(raw):
            raise ValueError("model text included advice this page does not show")
        parsed = _parse(raw)
        if parsed is None:
            raise ValueError("model text was not the checklist JSON")
        _apply(review, parsed)
    except Exception as exc:
        review["mode"] = "sample"
        review["mode_label"] = "Deterministic sample"
        review["mode_note"] = redact(
            f"The model call did not return a usable checklist ({exc.__class__.__name__}). Showing the computed sample.",
            env,
        )
        review["model"] = None
        return review

    review["mode"] = "llm"
    review["mode_label"] = "Claude"
    review["model"] = model
    review["mode_note"] = (
        f"The paragraphs came from Claude ({model}). The figures, the value range, and the verdict "
        "were computed in this app and were not taken from the model."
    )
    return review


def _apply(review: dict, parsed: dict) -> None:
    by_id = {step["id"]: step for step in review["steps"]}
    steps = parsed.get("steps")
    if isinstance(steps, list):
        for item in steps:
            if not isinstance(item, dict):
                continue
            step = by_id.get(item.get("id"))
            text = item.get("assessment")
            if step is None or not isinstance(text, str):
                continue
            cleaned = text.strip()
            if cleaned and not _forbidden(cleaned):
                step["assessment"] = cleaned
    for field, limit in (("known", 8), ("unknown", 12)):
        values = parsed.get(field)
        if not isinstance(values, list):
            continue
        strings = [str(item).strip() for item in values if str(item).strip()]
        strings = [item[:400] for item in strings[:limit]]
        if strings and not any(_forbidden(item) for item in strings):
            review[field] = strings
    question = parsed.get("next_question")
    if isinstance(question, str) and question.strip() and not _forbidden(question):
        review["next_question"] = question.strip()[:300]
