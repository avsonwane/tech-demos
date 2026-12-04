"""Optional checklist narration. Figures, the range, and the verdict stay computed.

CHAT_PROVIDER is anthropic (the default) or gemini. A missing key stays on
the deterministic sample. Compare mode calls both providers from service.py.
"""

from __future__ import annotations

import json

from redact import env_get, redact

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "claude-sonnet-4-5"
# Current top tier on https://ai.google.dev/gemini-api/docs/models (Gemini 4 Carbon).
DEFAULT_GEMINI_MODEL = "gemini-4-carbon"
# Cheaper Flash-tier model on that page. Set GEMINI_CHAT_MODEL to use it.
GEMINI_FLASH_MODEL = "gemini-3.8-flash"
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

INR_STYLE = (
    "The figures are in Indian rupees. Write every amount in crore (1,00,00,000) or lakh (1,00,000), "
    "not million or billion. At or above one lakh crore (1,00,000 crore), write lakh crore, "
    "for example ₹2.5 lakh crore. Use Indian digit grouping, such as 12,34,56,789."
)


def chat_provider(env: dict) -> str:
    raw = env_get(env, "CHAT_PROVIDER").lower()
    if raw == "gemini":
        return "gemini"
    return "anthropic"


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


def _system(record: dict) -> str:
    currency = str(record.get("currency") or "").strip().upper()
    if currency == "INR":
        return SYSTEM + "\n\n" + INR_STYLE
    return SYSTEM


def _user_text(review: dict, record: dict) -> str:
    payload = {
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
        "draft_steps": [{"id": step["id"], "assessment": step["assessment"]} for step in review["steps"]],
    }
    if str(record.get("currency") or "").strip().upper() == "INR":
        payload["amount_style"] = INR_STYLE
    return json.dumps(payload, default=str)


def _usage(provider: str, data: dict) -> dict | None:
    if provider == "anthropic":
        usage = data.get("usage")
        if not isinstance(usage, dict):
            return None
        incoming = usage.get("input_tokens")
        outgoing = usage.get("output_tokens")
    else:
        usage = data.get("usageMetadata")
        if not isinstance(usage, dict):
            return None
        incoming = usage.get("promptTokenCount")
        outgoing = usage.get("candidatesTokenCount")
    if incoming is None and outgoing is None:
        return None
    counted = {"input_tokens": incoming, "output_tokens": outgoing}
    total = usage.get("totalTokenCount") if provider == "gemini" else None
    if total is not None:
        counted["total_tokens"] = total
    return counted


def _reply_text(provider: str, data: dict) -> str:
    if provider == "gemini":
        candidates = data.get("candidates") or []
        if not candidates or not isinstance(candidates[0], dict):
            return ""
        parts = ((candidates[0].get("content") or {}).get("parts")) or []
        texts = []
        for part in parts:
            if isinstance(part, dict) and not part.get("thought"):
                texts.append(str(part.get("text") or ""))
        return "\n".join(texts)
    blocks = data.get("content")
    texts = []
    for block in blocks or []:
        if isinstance(block, dict) and block.get("type") == "text":
            texts.append(str(block.get("text") or ""))
    return "\n".join(texts)


def _call(provider: str, model: str, key: str, review: dict, record: dict, post) -> dict:
    system = _system(record)
    user = _user_text(review, record)
    if provider == "gemini":
        url = GEMINI_URL.format(model=model)
        headers = {"x-goog-api-key": key, "content-type": "application/json"}
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": 2500, "responseMimeType": "application/json"},
        }
    else:
        url = ANTHROPIC_URL
        headers = {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": 2500,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
    data = post(url, headers, payload)
    if not isinstance(data, dict):
        raise RuntimeError("model host returned an unexpected payload")
    return data


def speak(review: dict, record: dict, env: dict, post, provider: str) -> dict:
    """Narrate one provider. Does not turn a failure into the sample."""
    chosen = provider if provider in {"anthropic", "gemini"} else "anthropic"
    if chosen == "gemini":
        key = env_get(env, "GEMINI_API_KEY")
        model = env_get(env, "GEMINI_CHAT_MODEL") or DEFAULT_GEMINI_MODEL
        missing = (
            "No GEMINI_API_KEY is set. This checklist is computed from the figures. It is not a model reply."
        )
        label = "Gemini"
    else:
        key = env_get(env, "ANTHROPIC_API_KEY")
        model = env_get(env, "ANTHROPIC_MODEL") or DEFAULT_MODEL
        missing = (
            "No ANTHROPIC_API_KEY is set. This checklist is computed from the figures. It is not a model reply."
        )
        label = "Claude"
    if not key:
        return {"ok": False, "error": missing, "usage": None, "model": None, "review": None}
    try:
        data = _call(chosen, model, key, review, record, post)
        raw = _reply_text(chosen, data)
        if _forbidden(raw):
            raise ValueError("model text included advice this page does not show")
        parsed = _parse(raw)
        if parsed is None:
            raise ValueError("model text was not the checklist JSON")
        _apply(review, parsed)
        counted = _usage(chosen, data)
    except Exception as exc:
        return {
            "ok": False,
            "error": redact(f"{exc.__class__.__name__}: {exc}", env),
            "usage": None,
            "model": model,
            "review": None,
        }
    review["mode"] = "llm"
    review["mode_label"] = label
    review["model"] = model
    review["mode_note"] = (
        f"The paragraphs came from {label} ({model}). The figures, the value range, and the verdict "
        "were computed in this app and were not taken from the model."
    )
    return {"ok": True, "error": None, "usage": counted, "model": model, "review": review}


def narrate(review: dict, record: dict, env: dict, post) -> dict:
    outcome = speak(review, record, env, post, chat_provider(env))
    if outcome["ok"]:
        return outcome["review"]
    review["mode"] = "sample"
    review["mode_label"] = "Deterministic sample"
    review["model"] = None
    error = outcome["error"] or ""
    if "API_KEY" in error:
        review["mode_note"] = error
    else:
        name = error.split(":", 1)[0] or "Error"
        review["mode_note"] = redact(
            f"The model call did not return a usable checklist ({name}). Showing the computed sample.",
            env,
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
