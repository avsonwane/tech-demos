"""Live answers. The raw lane calls Claude. The ontology lane calls Auto Ontology.

Neither function logs an API key. With ``LENS_MOCK_MODELS=1`` both lanes talk
to the local bridge instead of Anthropic.
"""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from chat_provider import (
    GEMINI_CHAT_URL,
    anthropic_model,
    gemini_chat_model,
    model_for,
    usage_pair,
    use_chat_provider,
)
from gold import CALENDAR_NOTE, GOLD_SQL
from grade import execute_on, grade
from model_bridge import bridge_base, configure_library, ensure_bridge, mock_models
from sample_policy import blank_retrieval_samples
from shop import sqlite_url

def anthropic_configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned[: cleaned.rfind("```")]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("The model did not return JSON.")
    parsed = json.loads(cleaned[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("The model JSON was not an object.")
    return parsed


def raw_prompt(question: str, ddl: str, dialect: str) -> str:
    return (
        f"Write one {dialect} SELECT that answers the question. "
        "You may use only the schema below. Do not assume business meanings that are not in the names.\n\n"
        f"{CALENDAR_NOTE}\n\n"
        f"Schema:\n{ddl}\n\n"
        f"Question: {question}\n\n"
        'Return JSON only: {"sql": "...", "steps": ["...", "..."]}'
    )


def call_claude(question: str, ddl: str, dialect: str) -> dict[str, Any]:
    mock = mock_models()
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not mock and not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    payload = {
        "model": anthropic_model(),
        "max_tokens": 2000,
        "system": f"You translate a question into one {dialect} SELECT. Reply with JSON only.",
        "messages": [{"role": "user", "content": raw_prompt(question, ddl, dialect)}],
    }
    if mock:
        ensure_bridge()
        url = f"{bridge_base()}/messages"
        headers = {"content-type": "application/json"}
    else:
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": os.environ.get("ANTHROPIC_VERSION", "2023-06-01"),
        }
    request = Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=90) as response:
            body = json.loads(response.read().decode())
    except HTTPError as exc:
        detail = _redact(exc.read().decode(errors="replace")[:500])
        raise RuntimeError(f"Claude request failed ({exc.code}). {detail}") from exc
    parts = [block.get("text", "") for block in body.get("content", []) if block.get("type") == "text"]
    parsed = _extract_json("\n".join(parts))
    steps = parsed.get("steps") or []
    if not isinstance(steps, list):
        steps = [str(steps)]
    incoming, outgoing = usage_pair(body)
    return {
        "sql": str(parsed.get("sql") or ""),
        "steps": [str(step) for step in steps],
        "input_tokens": incoming,
        "output_tokens": outgoing,
    }


def _choice_text(body: dict[str, Any]) -> str:
    choices = body.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise RuntimeError("The chat response had no choices.")
    message = choices[0].get("message") or {}
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                parts.append(str(block.get("text") or ""))
        return "\n".join(parts)
    raise RuntimeError("The chat response had no text.")


def call_gemini(question: str, ddl: str, dialect: str) -> dict[str, Any]:
    """Raw-schema SQL from Gemini's OpenAI-compatible chat endpoint."""
    mock = mock_models()
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not mock and not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    payload = {
        "model": gemini_chat_model(),
        "messages": [
            {
                "role": "system",
                "content": f"You translate a question into one {dialect} SELECT. Reply with JSON only.",
            },
            {"role": "user", "content": raw_prompt(question, ddl, dialect)},
        ],
    }
    if mock:
        ensure_bridge()
        url = f"{bridge_base()}/chat/completions"
        headers = {"content-type": "application/json"}
    else:
        url = GEMINI_CHAT_URL
        headers = {"content-type": "application/json", "authorization": f"Bearer {key}"}
    request = Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=90) as response:
            body = json.loads(response.read().decode())
    except HTTPError as exc:
        detail = _redact(exc.read().decode(errors="replace")[:500])
        raise RuntimeError(f"Gemini request failed ({exc.code}). {detail}") from exc
    parsed = _extract_json(_choice_text(body))
    steps = parsed.get("steps") or []
    if not isinstance(steps, list):
        steps = [str(steps)]
    incoming, outgoing = usage_pair(body)
    return {
        "sql": str(parsed.get("sql") or ""),
        "steps": [str(step) for step in steps],
        "input_tokens": incoming,
        "output_tokens": outgoing,
    }


def call_chat(provider: str, question: str, ddl: str, dialect: str) -> dict[str, Any]:
    if provider == "gemini":
        return call_gemini(question, ddl, dialect)
    return call_claude(question, ddl, dialect)


def live_raw(
    question: str,
    ddl: str,
    *,
    url: str,
    dialect: str,
    preset_id: str | None,
    grade_it: bool,
    provider: str = "anthropic",
) -> dict[str, Any]:
    provider = "gemini" if provider == "gemini" else "anthropic"
    model = model_for(provider)
    name = "Gemini" if provider == "gemini" else "Claude"
    try:
        drafted = call_chat(provider, question, ddl, dialect)
    except Exception as exc:
        return _with_usage(_failed(str(exc), grade_it), provider, model, None, None)
    note = (
        f"Local mock with the raw schema only. Nothing was sent to {name}."
        if mock_models()
        else f"Live {name} call with the raw schema only. Graded against the known answer."
        if grade_it
        else f"Live {name} call with the raw schema only. This database has no known answer to grade."
    )
    return _with_usage(
        _finish(
            drafted["sql"],
            drafted["steps"],
            url=url,
            dialect=dialect,
            preset_id=preset_id,
            grade_it=grade_it,
            note=note,
        ),
        provider,
        model,
        drafted.get("input_tokens"),
        drafted.get("output_tokens"),
    )


def live_ontology(
    question: str,
    *,
    url: str,
    dialect: str,
    preset_id: str | None,
    grade_it: bool,
    provider: str = "anthropic",
) -> dict[str, Any]:
    """Ask Auto Ontology's text-to-SQL agent. Requires a compiled store."""
    provider = "gemini" if provider == "gemini" else "anthropic"
    model = model_for(provider)
    os.environ["CONNECTION_STRINGS"] = url
    try:
        with use_chat_provider(provider):
            return _ontology_body(
                question,
                url=url,
                dialect=dialect,
                preset_id=preset_id,
                grade_it=grade_it,
                provider=provider,
                model=model,
            )
    except Exception as exc:
        return _with_usage(
            _failed(
                "Auto Ontology's agent did not run. Build the ontology against the store first. "
                f"{type(exc).__name__}: {exc}",
                grade_it,
            ),
            provider,
            model,
            None,
            None,
        )


def _ontology_body(
    question: str,
    *,
    url: str,
    dialect: str,
    preset_id: str | None,
    grade_it: bool,
    provider: str,
    model: str,
) -> dict[str, Any]:
    configure_library()
    blank_retrieval_samples()
    from auto_ontology.connectors.registry import get_connectors, invalidate_connectors_cache
    from auto_ontology.retrieval.text_to_sql.main import stream_agent_response
    from auto_ontology.utils import get_data_objects_retriever, get_semantic_objects_retriever

    invalidate_connectors_cache()
    steps: list[str] = []
    sql = ""
    answer_text = ""
    try:
        for event in stream_agent_response(
            {
                "question": f"{question}\n\n{CALENDAR_NOTE}",
                "connectors": get_connectors(),
                "data_retriever": get_data_objects_retriever(),
                "semantic_retriever": get_semantic_objects_retriever(),
            }
        ):
            if event.get("type") == "step" and event.get("phase") == "end" and event.get("thought"):
                steps.append(str(event["thought"]))
            elif event.get("type") == "sql" and event.get("sql"):
                sql = str(event["sql"])
            elif event.get("type") == "result":
                answer = event.get("answer") or {}
                if isinstance(answer, dict):
                    sql = str(answer.get("sql_code") or sql)
                    answer_text = str(answer.get("response") or "")
                    if answer.get("thoughts"):
                        steps.append(str(answer["thoughts"]))
            elif event.get("type") == "error":
                return _with_usage(
                    _failed(str(event.get("message") or "Auto Ontology agent failed"), grade_it),
                    provider,
                    model,
                    None,
                    None,
                )
    except Exception as exc:
        return _with_usage(
            _failed(
                "Auto Ontology's agent did not run. Build the ontology against the store first. "
                f"{type(exc).__name__}: {exc}",
                grade_it,
            ),
            provider,
            model,
            None,
            None,
        )
    if answer_text:
        steps.append(answer_text)
    name = "Gemini" if provider == "gemini" else "Claude"
    return _with_usage(
        _finish(
            sql,
            steps,
            url=url,
            dialect=dialect,
            preset_id=preset_id,
            grade_it=grade_it,
            note=(
                f"Local mock of stream_agent_response. Nothing was sent to {name}."
                if mock_models()
                else f"Live Auto Ontology agent on {name}. Graded against the known answer."
                if grade_it
                else f"Live Auto Ontology agent on {name}. This database has no known answer to grade."
            ),
        ),
        provider,
        model,
        None,
        None,
    )


def sqlite_source(path: Any) -> str:
    return sqlite_url(path)


def _finish(
    sql: str,
    steps: list[str],
    *,
    url: str,
    dialect: str,
    preset_id: str | None,
    grade_it: bool,
    note: str,
) -> dict[str, Any]:
    if grade_it and preset_id and preset_id in GOLD_SQL:
        from pathlib import Path

        graded = grade(Path(url.removeprefix("sqlite://")), sql, GOLD_SQL[preset_id])
        return {
            "sql": sql,
            "steps": steps,
            "columns": graded["columns"],
            "rows": graded["rows"],
            "error": graded["error"],
            "correct": graded["correct"] if not graded["error"] else False,
            "marker": graded["marker"] if not graded["error"] else "incorrect",
            "note": note,
        }
    graded = execute_on(url, sql, dialect) if sql else {"columns": [], "rows": [], "error": "No SQL."}
    return {
        "sql": sql,
        "steps": steps,
        "columns": graded["columns"],
        "rows": graded["rows"],
        "error": graded["error"],
        "correct": None,
        "marker": "ungraded",
        "note": note,
    }


def _redact(message: str) -> str:
    from model_bridge import _redact as redact_keys
    import re

    cleaned = redact_keys(message)
    return re.sub(r"postgres(?:ql)?://\S+", "postgresql://[redacted]", cleaned)


def _with_usage(
    lane: dict[str, Any],
    provider: str,
    model: str,
    input_tokens: int | None,
    output_tokens: int | None,
) -> dict[str, Any]:
    lane["provider"] = provider
    lane["model"] = model
    lane["input_tokens"] = input_tokens
    lane["output_tokens"] = output_tokens
    return lane


def _failed(message: str, grade_it: bool) -> dict[str, Any]:
    return {
        "sql": "",
        "steps": [],
        "columns": [],
        "rows": [],
        "error": _redact(message),
        "correct": False if grade_it else None,
        "marker": "incorrect" if grade_it else "ungraded",
        "note": "The live call failed.",
    }
