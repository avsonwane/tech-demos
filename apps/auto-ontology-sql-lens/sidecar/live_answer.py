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

from gold import CALENDAR_NOTE, GOLD_SQL
from grade import execute_on, grade
from model_bridge import bridge_base, chat_model, configure_library, ensure_bridge, mock_models
from sample_policy import blank_retrieval_samples
from shop import sqlite_url

DEFAULT_MODEL = "claude-sonnet-4-5"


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
        "model": chat_model() or DEFAULT_MODEL,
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
    return {"sql": str(parsed.get("sql") or ""), "steps": [str(step) for step in steps]}


def live_raw(
    question: str,
    ddl: str,
    *,
    url: str,
    dialect: str,
    preset_id: str | None,
    grade_it: bool,
) -> dict[str, Any]:
    try:
        drafted = call_claude(question, ddl, dialect)
    except Exception as exc:
        return _failed(str(exc), grade_it)
    return _finish(
        drafted["sql"],
        drafted["steps"],
        url=url,
        dialect=dialect,
        preset_id=preset_id,
        grade_it=grade_it,
        note=(
            "Local mock with the raw schema only. Nothing was sent to Anthropic."
            if mock_models()
            else "Live Claude call with the raw schema only. Graded against the known answer."
            if grade_it
            else "Live Claude call with the raw schema only. This database has no known answer to grade."
        ),
    )


def live_ontology(
    question: str,
    *,
    url: str,
    dialect: str,
    preset_id: str | None,
    grade_it: bool,
) -> dict[str, Any]:
    """Ask Auto Ontology's text-to-SQL agent. Requires a compiled store."""
    os.environ["CONNECTION_STRINGS"] = url
    try:
        configure_library()
        blank_retrieval_samples()
        from auto_ontology.connectors.registry import get_connectors, invalidate_connectors_cache
        from auto_ontology.retrieval.text_to_sql.main import stream_agent_response
        from auto_ontology.utils import get_data_objects_retriever, get_semantic_objects_retriever

        invalidate_connectors_cache()
        steps: list[str] = []
        sql = ""
        answer_text = ""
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
                return _failed(str(event.get("message") or "Auto Ontology agent failed"), grade_it)
    except Exception as exc:
        return _failed(
            "Auto Ontology's agent did not run. Build the ontology against the store first. "
            f"{type(exc).__name__}: {exc}",
            grade_it,
        )
    if answer_text:
        steps.append(answer_text)
    return _finish(
        sql,
        steps,
        url=url,
        dialect=dialect,
        preset_id=preset_id,
        grade_it=grade_it,
        note=(
            "Local mock of stream_agent_response. Nothing was sent to Anthropic or Google."
            if mock_models()
            else "Live Auto Ontology agent (stream_agent_response). Graded against the known answer."
            if grade_it
            else "Live Auto Ontology agent (stream_agent_response). This database has no known answer to grade."
        ),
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
