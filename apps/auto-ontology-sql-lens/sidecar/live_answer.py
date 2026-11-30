"""Live answers. The raw lane calls Claude. The ontology lane calls Auto Ontology.

Neither function logs the API key. Tests do not import the network path.
"""

from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from gold import CALENDAR_NOTE, GOLD_SQL
from grade import grade
from shop import schema_ddl

DEFAULT_MODEL = "claude-sonnet-4-5"
PROXY_PORT = 8014
_proxy_lock = threading.Lock()
_proxy_started = False


def anthropic_configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


def _model() -> str:
    return os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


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


def raw_prompt(question: str, ddl: str) -> str:
    return (
        "Write one SQLite SELECT that answers the question. "
        "You may use only the schema below. Do not assume business meanings that are not in the names.\n\n"
        f"{CALENDAR_NOTE}\n\n"
        f"Schema:\n{ddl}\n\n"
        f"Question: {question}\n\n"
        'Return JSON only: {"sql": "...", "steps": ["...", "..."]}'
    )


def call_claude(question: str, ddl: str) -> dict[str, Any]:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    payload = {
        "model": _model(),
        "max_tokens": 2000,
        "system": "You translate a question into one SQLite SELECT. Reply with JSON only.",
        "messages": [{"role": "user", "content": raw_prompt(question, ddl)}],
    }
    request = Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(payload).encode(),
        headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": os.environ.get("ANTHROPIC_VERSION", "2023-06-01"),
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=90) as response:
            body = json.loads(response.read().decode())
    except HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:500]
        raise RuntimeError(f"Claude request failed ({exc.code}). {detail}") from exc
    parts = [block.get("text", "") for block in body.get("content", []) if block.get("type") == "text"]
    parsed = _extract_json("\n".join(parts))
    steps = parsed.get("steps") or []
    if not isinstance(steps, list):
        steps = [str(steps)]
    return {"sql": str(parsed.get("sql") or ""), "steps": [str(step) for step in steps]}


def live_raw(path: Path, question: str, preset_id: str | None) -> dict[str, Any]:
    try:
        drafted = call_claude(question, schema_ddl(path))
    except Exception as exc:
        return _failed(str(exc))
    if preset_id and preset_id in GOLD_SQL:
        graded = grade(path, drafted["sql"], GOLD_SQL[preset_id])
        marker = graded["marker"]
        correct = graded["correct"]
        note = "Live Claude call with the raw schema only. Graded against the known answer."
    else:
        from grade import execute_select

        graded = execute_select(path, drafted["sql"])
        marker = "ungraded"
        correct = None
        note = "Live Claude call with the raw schema only. This question has no known answer to grade."
    return {
        "sql": drafted["sql"],
        "steps": drafted["steps"],
        "columns": graded["columns"],
        "rows": graded["rows"],
        "error": graded["error"],
        "correct": correct,
        "marker": "incorrect" if graded["error"] and preset_id else marker,
        "note": note,
    }


def _failed(message: str) -> dict[str, Any]:
    # Never include the key. Callers pass exception text that we already trimmed.
    redacted = message.replace(os.environ.get("ANTHROPIC_API_KEY", "\0"), "[redacted]")
    return {
        "sql": "",
        "steps": [],
        "columns": [],
        "rows": [],
        "error": redacted,
        "correct": False,
        "marker": "incorrect",
        "note": "The live call failed.",
    }


class _BridgeHandler(BaseHTTPRequestHandler):
    """Forward OpenAI chat completions to Anthropic and strip an ``openai/`` model prefix.

    Auto Ontology sends ChatOpenAI whenever the model id starts with ``openai/``.
    Anthropic's compatible endpoint expects the bare Claude model id.
    """

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode() or "{}")
        except json.JSONDecodeError:
            self.send_error(400)
            return
        model = str(payload.get("model") or "")
        if model.startswith("openai/"):
            payload["model"] = model.removeprefix("openai/")
        key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        request = Request(
            "https://api.anthropic.com/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={
                "content-type": "application/json",
                "authorization": f"Bearer {key}",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=120) as response:
                data = response.read()
                status = response.status
        except HTTPError as exc:
            data = exc.read()
            status = exc.code
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def ensure_anthropic_bridge() -> str:
    """Start the bridge once. Returns the OpenAI-style base URL."""
    global _proxy_started
    with _proxy_lock:
        if not _proxy_started:
            server = ThreadingHTTPServer(("127.0.0.1", PROXY_PORT), _BridgeHandler)
            thread = threading.Thread(target=server.serve_forever, name="anthropic-bridge", daemon=True)
            thread.start()
            _proxy_started = True
    return f"http://127.0.0.1:{PROXY_PORT}/v1"


def _point_library_at_claude() -> None:
    base = ensure_anthropic_bridge()
    model = f"openai/{_model()}"
    key = os.environ["ANTHROPIC_API_KEY"]
    for prefix in ("REASONING", "NON_REASONING", "DEFAULT_MODELS"):
        os.environ[f"{prefix}_API_KEY"] = key
        os.environ[f"{prefix}_ENDPOINT"] = base
        os.environ[f"{prefix}_MODEL"] = model


def live_ontology(path: Path, question: str, preset_id: str | None) -> dict[str, Any]:
    """Ask Auto Ontology's text-to-SQL agent. Requires a compiled store."""
    os.environ["CONNECTION_STRINGS"] = sqlite_url(path)
    try:
        _point_library_at_claude()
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
                return _failed(str(event.get("message") or "Auto Ontology agent failed"))
    except Exception as exc:
        return _failed(
            "Auto Ontology's agent did not run. Compilation needs Postgres, pgvector, "
            f"and an embedding endpoint. {type(exc).__name__}: {exc}"
        )
    if answer_text:
        steps.append(answer_text)
    if preset_id and preset_id in GOLD_SQL:
        graded = grade(path, sql, GOLD_SQL[preset_id])
        return {
            "sql": sql,
            "steps": steps,
            "columns": graded["columns"],
            "rows": graded["rows"],
            "error": graded["error"],
            "correct": graded["correct"] if not graded["error"] else False,
            "marker": graded["marker"] if not graded["error"] else "incorrect",
            "note": "Live Auto Ontology agent (stream_agent_response). Graded against the known answer.",
        }
    from grade import execute_select

    graded = execute_select(path, sql) if sql else {"columns": [], "rows": [], "error": "No SQL."}
    return {
        "sql": sql,
        "steps": steps,
        "columns": graded["columns"],
        "rows": graded["rows"],
        "error": graded["error"],
        "correct": None,
        "marker": "ungraded",
        "note": "Live Auto Ontology agent. This question has no known answer to grade.",
    }
