"""Optional checklist narration. Figures, the range, and the verdict stay computed.

CHAT_PROVIDER is anthropic (the default) or gemini. A missing key stays on
the deterministic sample. Compare mode calls both providers from service.py.

Both providers share one parser. A reply is rejected only after a fence strip,
a brace-matched JSON extract, a schema normalize, and one repair retry.
The page names the provider and a short reason. The sidecar console gets the
redacted detail. Keys are never logged.
"""

from __future__ import annotations

import json
import sys

from redact import env_get, redact

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# claude-sonnet-4-5 is the alias the owner already runs successfully.
# Anthropic's current Sonnet id is claude-sonnet-5-5; ANTHROPIC_MODEL selects it.
# Sonnet 5.5 rejects tool_choice type "tool" and type "any" with HTTP 400.
DEFAULT_MODEL = "claude-sonnet-4-5"
ANTHROPIC_VERSION = "2023-06-01"
# Current top tier on https://ai.google.dev/gemini-api/docs/models (Gemini 4 Carbon).
# Confirmed on that page as model code gemini-4-carbon. Thinking is on by default
# and counts against maxOutputTokens, so the call sets thinkingLevel LOW.
DEFAULT_GEMINI_MODEL = "gemini-4-carbon"
# Cheaper Flash-tier model on that page. Set GEMINI_CHAT_MODEL to use it.
GEMINI_FLASH_MODEL = "gemini-3.8-flash"
# Eight short paragraphs plus the lists. 2500 was shared by both providers and
# was also the thinking budget on Gemini, so the JSON came back cut off.
MAX_OUTPUT_TOKENS = 8192
TOOL_NAME = "buffett_checklist"
STEP_IDS = (
    "circle",
    "business",
    "moat",
    "numbers",
    "management",
    "price",
    "what_breaks",
    "temperament",
)
VERDICTS = {
    "worth studying": "worth studying",
    "wait for price": "wait for price",
    "too hard": "too hard",
}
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

Return only the checklist object: eight steps (circle, business, moat, numbers, management, price, what_breaks, temperament), each with an assessment string, plus known, unknown, and next_question. Do not wrap it in prose.

Do not include a verdict. The app already decided the verdict and the value range. Describe the margin of safety as a gap. Do not tell the reader to buy or sell, and do not name a price target."""

INR_STYLE = (
    "The figures are in Indian rupees. Write every amount in crore (1,00,00,000) or lakh (1,00,000), "
    "not million or billion. At or above one lakh crore (1,00,000 crore), write lakh crore, "
    "for example ₹2.5 lakh crore. Use Indian digit grouping, such as 12,34,56,789."
)

_STEP_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string", "enum": list(STEP_IDS)},
        "assessment": {"type": "string"},
    },
    "required": ["id", "assessment"],
}

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "steps": {"type": "array", "items": _STEP_SCHEMA},
        "known": {"type": "array", "items": {"type": "string"}},
        "unknown": {"type": "array", "items": {"type": "string"}},
        "next_question": {"type": "string"},
    },
    "required": ["steps", "known", "unknown", "next_question"],
}

def _strict_object(properties: dict, required: list[str]) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


# Sonnet 5.5 strict tool use rejects a schema object that omits additionalProperties: false.
ANTHROPIC_INPUT_SCHEMA = _strict_object(
    {
        "steps": {
            "type": "array",
            "items": _strict_object(
                {
                    "id": {"type": "string", "enum": list(STEP_IDS)},
                    "assessment": {"type": "string"},
                },
                ["id", "assessment"],
            ),
        },
        "known": {"type": "array", "items": {"type": "string"}},
        "unknown": {"type": "array", "items": {"type": "string"}},
        "next_question": {"type": "string"},
    },
    ["steps", "known", "unknown", "next_question"],
)

ANTHROPIC_TOOL = {
    "name": TOOL_NAME,
    "description": "Checklist paragraphs only. No verdict, no price target, and no buy or sell instruction.",
    "input_schema": ANTHROPIC_INPUT_SCHEMA,
    "strict": True,
}

ANTHROPIC_TOOL_NOTE = "Call the buffett_checklist tool with that object. Do not answer in prose."


class ChecklistError(Exception):
    def __init__(self, short: str, detail: str) -> None:
        super().__init__(short)
        self.short = short
        self.detail = detail


def chat_provider(env: dict) -> str:
    raw = env_get(env, "CHAT_PROVIDER").lower()
    if raw == "gemini":
        return "gemini"
    return "anthropic"


def _forbidden(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in FORBIDDEN)


def _label(provider: str) -> str:
    return "Gemini" if provider == "gemini" else "Claude"


def _console(env: dict, detail: str) -> None:
    print(redact(detail, env), file=sys.stderr, flush=True)


def _strip_fences(text: str) -> str:
    cleaned = text.replace("```json", "").replace("```JSON", "").replace("```", "")
    return cleaned.strip()


def _json_object(text: str) -> dict | None:
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(text[start : index + 1])
                except json.JSONDecodeError:
                    return None
                return parsed if isinstance(parsed, dict) else None
    return None


def _parse(raw: str) -> dict | None:
    text = _strip_fences(raw.strip())
    parsed = _json_object(text)
    if parsed is not None:
        return parsed
    try:
        whole = json.loads(text)
    except json.JSONDecodeError:
        return None
    return whole if isinstance(whole, dict) else None


def normalize_verdict(value: object) -> str | None:
    """Map a model verdict onto the three app words. The computed verdict is kept."""
    if not isinstance(value, str):
        return None
    key = " ".join(value.strip().lower().replace("_", " ").replace("-", " ").split())
    return VERDICTS.get(key)


def _as_text(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    return ""


def _step_map(parsed: dict) -> dict[str, str]:
    raw = parsed.get("steps")
    found: dict[str, str] = {}
    if isinstance(raw, dict):
        items = []
        for key, value in raw.items():
            if isinstance(value, dict):
                items.append({"id": key, "assessment": value.get("assessment", value.get("text"))})
            else:
                items.append({"id": key, "assessment": value})
        raw = items
    if not isinstance(raw, list):
        return found
    for item in raw:
        if not isinstance(item, dict):
            continue
        step_id = item.get("id")
        text = _as_text(item.get("assessment"))
        if isinstance(step_id, str) and text:
            found[step_id] = text
    return found


def _system(record: dict, provider: str) -> str:
    text = SYSTEM
    if str(record.get("currency") or "").strip().upper() == "INR":
        text += "\n\n" + INR_STYLE
    if provider == "anthropic":
        text += "\n\n" + ANTHROPIC_TOOL_NOTE
    return text


def _user_text(review: dict, record: dict, repair: str | None) -> str:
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
    if repair:
        payload["repair"] = repair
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


def _finish(provider: str, data: dict) -> str:
    if provider == "gemini":
        candidates = data.get("candidates") or []
        if candidates and isinstance(candidates[0], dict):
            return str(candidates[0].get("finishReason") or "")
        return ""
    return str(data.get("stop_reason") or "")


def _truncated(finish: str) -> bool:
    return "MAX_TOKENS" in finish.upper()


def _host_message(data: dict) -> str | None:
    error = data.get("error")
    if isinstance(error, dict):
        message = error.get("message") or error.get("status")
        return str(message) if message else "model host returned an error"
    if isinstance(error, str) and error.strip():
        return error.strip()
    return None


def _from_texts(texts: list[str]) -> tuple[dict | None, str]:
    raw = "\n".join(text for text in texts if text)
    for text in texts:
        parsed = _parse(text)
        if parsed is not None:
            return parsed, raw
    return _parse(raw), raw


def _extract(provider: str, data: dict) -> tuple[dict | None, str]:
    if provider == "anthropic":
        blocks = data.get("content") or []
        texts: list[str] = []
        for block in blocks:
            if not isinstance(block, dict):
                continue
            kind = block.get("type")
            if kind == "tool_use":
                tool_input = block.get("input")
                if isinstance(tool_input, dict):
                    return tool_input, json.dumps(tool_input)
                if isinstance(tool_input, str):
                    texts.append(tool_input)
            elif kind == "text":
                texts.append(str(block.get("text") or ""))
        return _from_texts(texts)
    candidates = data.get("candidates") or []
    if not candidates or not isinstance(candidates[0], dict):
        return None, ""
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    texts = []
    for part in parts:
        if not isinstance(part, dict) or part.get("thought") is True:
            continue
        if part.get("text"):
            texts.append(str(part.get("text") or ""))
    return _from_texts(texts)


def _call(provider: str, model: str, key: str, review: dict, record: dict, post, repair: str | None) -> dict:
    system = _system(record, provider)
    user = _user_text(review, record, repair)
    if provider == "gemini":
        url = GEMINI_URL.format(model=model)
        headers = {"x-goog-api-key": key, "content-type": "application/json"}
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "maxOutputTokens": MAX_OUTPUT_TOKENS,
                "responseMimeType": "application/json",
                "responseSchema": RESPONSE_SCHEMA,
                "thinkingConfig": {"thinkingLevel": "LOW"},
            },
        }
    else:
        url = ANTHROPIC_URL
        headers = {
            "x-api-key": key,
            "anthropic-version": ANTHROPIC_VERSION,
            "content-type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "system": system,
            "tools": [ANTHROPIC_TOOL],
            "tool_choice": {"type": "auto"},
            "messages": [{"role": "user", "content": user}],
        }
    data = post(url, headers, payload)
    if not isinstance(data, dict):
        raise RuntimeError("model host returned an unexpected payload")
    return data


def _detail(label: str, model: str, attempt: int, finish: str, raw: str, short: str) -> str:
    snippet = raw.replace("\n", " ")[:800]
    return (
        f"buffett-lens {label} model={model} attempt={attempt} finish={finish or 'none'} "
        f"reason={short} reply={snippet or '[empty]'}"
    )


def _reject(label: str, model: str, attempt: int, finish: str, raw: str, short: str) -> None:
    raise ChecklistError(short, _detail(label, model, attempt, finish, raw, short))


def _read_reply(provider: str, label: str, model: str, attempt: int, data: dict, review: dict) -> tuple[dict, dict | None]:
    host = _host_message(data)
    finish = _finish(provider, data)
    if host:
        _reject(label, model, attempt, finish, host, f"{label}: {host}")
    parsed, raw = _extract(provider, data)
    if parsed is None:
        if _truncated(finish):
            _reject(label, model, attempt, finish, raw, f"{label}: reply truncated (MAX_TOKENS)")
        if raw and _forbidden(raw):
            _reject(label, model, attempt, finish, raw, f"{label}: reply included advice this page does not show")
        _reject(label, model, attempt, finish, raw, f"{label}: reply was not the checklist JSON")
    normalize_verdict(parsed.get("verdict"))
    applied = _apply(review, parsed)
    if applied == 0:
        texts = list(_step_map(parsed).values())
        if texts and all(_forbidden(text) for text in texts):
            _reject(label, model, attempt, finish, raw, f"{label}: reply included advice this page does not show")
        number = _first_missing(review, _step_map(parsed))
        _reject(label, model, attempt, finish, raw, f"{label}: missing step {number}")
    return parsed, _usage(provider, data)


def speak(review: dict, record: dict, env: dict, post, provider: str) -> dict:
    """Narrate one provider. Does not turn a failure into the sample."""
    chosen = provider if provider in {"anthropic", "gemini"} else "anthropic"
    label = _label(chosen)
    if chosen == "gemini":
        key = env_get(env, "GEMINI_API_KEY")
        model = env_get(env, "GEMINI_CHAT_MODEL") or DEFAULT_GEMINI_MODEL
        missing = (
            "No GEMINI_API_KEY is set. This checklist is computed from the figures. It is not a model reply."
        )
    else:
        key = env_get(env, "ANTHROPIC_API_KEY")
        model = env_get(env, "ANTHROPIC_MODEL") or DEFAULT_MODEL
        missing = (
            "No ANTHROPIC_API_KEY is set. This checklist is computed from the figures. It is not a model reply."
        )
    if not key:
        return {"ok": False, "error": missing, "usage": None, "model": None, "review": None}
    repair: str | None = None
    last_short = f"{label}: reply was not the checklist JSON"
    for attempt in (1, 2):
        try:
            data = _call(chosen, model, key, review, record, post, repair)
            _read_reply(chosen, label, model, attempt, data, review)
        except ChecklistError as exc:
            last_short = redact(exc.short, env)
            _console(env, exc.detail)
            repair = last_short
            continue
        except Exception as exc:
            last_short = redact(f"{label}: {exc}", env)
            _console(env, f"buffett-lens {label} model={model} attempt={attempt} reason={last_short}")
            repair = last_short
            continue
        review["mode"] = "llm"
        review["mode_label"] = label
        review["model"] = model
        review["mode_note"] = (
            f"The paragraphs came from {label} ({model}). The figures, the value range, and the verdict "
            "were computed in this app and were not taken from the model."
        )
        counted = _usage(chosen, data)
        return {"ok": True, "error": None, "usage": counted, "model": model, "review": review}
    return {"ok": False, "error": last_short, "usage": None, "model": model, "review": None}


def narrate(review: dict, record: dict, env: dict, post) -> dict:
    outcome = speak(review, record, env, post, chat_provider(env))
    if outcome["ok"]:
        return outcome["review"]
    review["mode"] = "sample"
    review["mode_label"] = "Deterministic sample"
    review["model"] = None
    error = outcome["error"] or "The model call did not return a usable checklist."
    if "API_KEY" in error:
        review["mode_note"] = error
    else:
        note = error if "Showing the computed sample" in error else f"{error} Showing the computed sample."
        review["mode_note"] = redact(note, env)
    return review


def _first_missing(review: dict, found: dict[str, str]) -> int:
    for index, step in enumerate(review.get("steps") or [], start=1):
        step_id = step.get("id")
        number = step.get("n") or index
        text = found.get(step_id, "")
        if not text or _forbidden(text):
            return int(number)
    return 1


def _apply(review: dict, parsed: dict) -> int:
    by_id = {step["id"]: step for step in review["steps"]}
    updates = []
    for step_id, text in _step_map(parsed).items():
        step = by_id.get(step_id)
        if step is None or _forbidden(text):
            continue
        updates.append((step, text))
    if not updates:
        return 0
    for step, text in updates:
        step["assessment"] = text
    for field, limit in (("known", 8), ("unknown", 12)):
        values = parsed.get(field)
        if not isinstance(values, list):
            continue
        strings = [_as_text(item) for item in values]
        strings = [item[:400] for item in strings if item]
        if strings and not any(_forbidden(item) for item in strings):
            review[field] = strings
    question = parsed.get("next_question")
    question_text = _as_text(question)
    if question_text and not _forbidden(question_text):
        review["next_question"] = question_text[:300]
    return len(updates)
