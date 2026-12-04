"""Local OpenAI-compatible bridge for Auto Ontology.

Auto Ontology sends chat to whatever ``REASONING_ENDPOINT`` is set to, and it
only selects ``ChatOpenAI`` when the model id starts with ``openai/``,
``azure/``, or ``aws/``. Anthropic's id is ``claude-sonnet-4-5``, so the
bridge advertises ``openai/claude-sonnet-4-5`` and strips the prefix before
forwarding.

Embeddings are the other way around. The library posts NVIDIA fields
(``input_type``, ``truncate``, ``modality``) and does not send ``dimensions``.
The store column is 2048-d (``vector``, then ``halfvec`` when pgvector can
build the index). Gemini's OpenAI-compatible endpoint honors ``dimensions``
for any size from 128 to 3072 and does not use those NVIDIA fields, so the
bridge drops them and asks for 2048. ``gemini-embedding-001`` does not
normalize a truncated vector; the bridge does. The endpoint also omits
``index`` when the value is 0, and the OpenAI client then stores ``None``.
Auto Ontology rejects that shape (``sorted(indexes) != range(n)``), including
the one-input retrieve call, whose error still says "1 vector(s) for 1
input(s)". The bridge writes the missing index back before the client parses
the body.

Rerank is used only while compiling bridge-table metrics. There is no Gemini
rerank API. The bridge scores passages locally and the text never leaves the
machine.

``LENS_MOCK_MODELS=1`` answers every call locally. Tests use that. Nothing is
forwarded, and request bodies are not logged.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from chat_provider import (
    completion_target,
    install_chat_hooks,
    library_model_name,
    note_usage,
    provider_of_model,
)

BRIDGE_PORT = 8014
EMBED_DIMENSIONS = 2048
DEFAULT_EMBED_MODEL = "gemini-embedding-001"

_lock = threading.Lock()
_started = False


class BridgeStats:
    chat = 0
    embed = 0
    rerank = 0
    messages = 0
    forwarded = 0
    embed_inputs: list[str] = []
    chat_inputs: list[str] = []


STATS = BridgeStats()


def mock_models() -> bool:
    return os.environ.get("LENS_MOCK_MODELS", "").strip() == "1"


def chat_model() -> str:
    """Anthropic model id. Gemini chat uses :func:`chat_provider.gemini_chat_model`."""
    from chat_provider import anthropic_model

    return anthropic_model()


def embed_model() -> str:
    return os.environ.get("GEMINI_EMBED_MODEL", DEFAULT_EMBED_MODEL).strip() or DEFAULT_EMBED_MODEL


def bridge_base() -> str:
    return f"http://127.0.0.1:{BRIDGE_PORT}/v1"


def _redact(text: str) -> str:
    redacted = text
    for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "POSTGRES_PASSWORD"):
        value = os.environ.get(name, "")
        if len(value) >= 4:
            redacted = redacted.replace(value, "[redacted]")
    return redacted


def _walk(schema: dict[str, Any], defs: dict[str, Any], prompt: str, depth: int = 0) -> Any:
    if depth > 8:
        return "Noted"
    if "$ref" in schema:
        name = str(schema["$ref"]).rsplit("/", 1)[-1]
        return _walk(defs.get(name, {"type": "string"}), defs, prompt, depth + 1)
    if "anyOf" in schema:
        for option in schema["anyOf"]:
            if option.get("type") != "null":
                return _walk(option, defs, prompt, depth + 1)
        return None
    kind = schema.get("type")
    if kind == "object" or "properties" in schema:
        properties = schema.get("properties") or {}
        required = schema.get("required") or list(properties)
        built: dict[str, Any] = {}
        for key in required:
            built[key] = _fill_property(key, properties.get(key, {"type": "string"}), defs, prompt, depth + 1)
        return built
    if kind == "array":
        return []
    if kind == "boolean":
        return False
    if kind in {"integer", "number"}:
        return 0
    return "Noted"


def _shop_sql() -> str:
    return (
        "SELECT g.reg_nm, COUNT(*) AS n "
        "FROM cust_mstr c JOIN geo_dim g ON c.reg_cd = g.reg_cd "
        "GROUP BY g.reg_nm ORDER BY g.reg_nm"
    )


def _fill_property(key: str, schema: dict[str, Any], defs: dict[str, Any], prompt: str, depth: int) -> Any:
    lowered = key.lower()
    if lowered in {"sql", "sql_code", "query", "statement"} and "cust_mstr" in prompt:
        return _shop_sql()
    if lowered == "terms" and "source_column=" in prompt:
        return [_term_from_prompt(prompt)]
    if lowered == "synonyms":
        return []
    return _walk(schema, defs, prompt, depth)


def _term_from_prompt(prompt: str) -> dict[str, Any]:
    table = ""
    for line in prompt.splitlines():
        if line.lower().startswith("table:"):
            table = line.split(":", 1)[1].strip()
            break
    titles = {
        "t_ord_hdr": "Order Header",
        "t_ord_ln": "Order Line",
        "cust_mstr": "Customer Master",
        "geo_dim": "Geo Dim",
        "wh_reg": "Warehouse Code",
    }
    columns = []
    for line in prompt.splitlines():
        marker = "source_column="
        if marker not in line:
            continue
        name = line.split(marker, 1)[1].split()[0].strip(" ,)")
        if not name:
            continue
        label = " ".join(part.capitalize() for part in name.split("_"))
        columns.append({"source_column": name, "display_name": label})
    return {
        "name": titles.get(table, "Business Entity"),
        "description": f"Business entity stored in {table or 'the table'}.",
        "attributes": columns,
    }


def fill_tool_arguments(parameters: dict[str, Any], prompt: str) -> dict[str, Any]:
    defs = parameters.get("$defs") or parameters.get("definitions") or {}
    filled = _walk(parameters, defs, prompt)
    return filled if isinstance(filled, dict) else {"value": filled}


def _prompt_text(payload: dict[str, Any]) -> str:
    parts: list[str] = []
    for message in payload.get("messages") or []:
        content = message.get("content") if isinstance(message, dict) else ""
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and isinstance(block.get("text"), str):
                    parts.append(block["text"])
    return "\n".join(parts)


def _tool_names(tools: list[Any]) -> list[str]:
    names = []
    for tool in tools:
        function = tool.get("function") if isinstance(tool, dict) else None
        names.append(str((function or {}).get("name") or ""))
    return names


def _agent_arguments(payload: dict[str, Any], names: list[str]) -> tuple[str, dict[str, Any]] | None:
    """Drive Auto Ontology's retrieve/submit loop for the synthetic shop.

    Compilation tools are not these names, so they keep the schema filler.
    """
    if "retrieve" not in names or "submit" not in names:
        return None
    roles = [
        message.get("role")
        for message in payload.get("messages") or []
        if isinstance(message, dict)
    ]
    if "tool" not in roles:
        return "retrieve", {"query": "cust_mstr geo_dim Customer Master Order Header"}
    return (
        "submit",
        {
            "sql": _shop_sql(),
            "response": "Counted customers in each geo_dim region, joined from cust_mstr.reg_cd.",
            "assumptions": "The region is geo_dim, not the warehouse code.",
        },
    )


def chat_completion(payload: dict[str, Any]) -> dict[str, Any]:
    prompt = _prompt_text(payload)
    STATS.chat_inputs.append(prompt)
    tools = payload.get("tools") or []
    message: dict[str, Any]
    agent = _agent_arguments(payload, _tool_names(tools)) if tools else None
    if agent is not None:
        name, arguments = agent
        message = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_lens",
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(arguments)},
                }
            ],
        }
        finish = "tool_calls"
    elif tools:
        tool = tools[0].get("function") or {}
        name = str(tool.get("name") or "respond")
        parameters = tool.get("parameters") or {"type": "object", "properties": {}}
        if isinstance(parameters, str):
            parameters = json.loads(parameters)
        arguments = fill_tool_arguments(parameters, _prompt_text(payload))
        message = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_lens",
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(arguments)},
                }
            ],
        }
        finish = "tool_calls"
    else:
        if "cust_mstr" in prompt:
            content = json.dumps({"sql": _shop_sql(), "steps": ["Counted rows by geo_dim.reg_nm."]})
        else:
            content = "No stored sample was required for this step."
        message = {"role": "assistant", "content": content}
        finish = "stop"
    model = str(payload.get("model") or "")
    outgoing = 22 if provider_of_model(model) == "gemini" else 7
    return {
        "id": "chatcmpl-lens",
        "object": "chat.completion",
        "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": {"prompt_tokens": 11, "completion_tokens": outgoing, "total_tokens": 11 + outgoing},
    }


def embedding_body(payload: dict[str, Any]) -> dict[str, Any]:
    raw = payload.get("input")
    texts = raw if isinstance(raw, list) else [raw]
    data = []
    for index, text in enumerate(texts):
        rendered = text if isinstance(text, str) else json.dumps(text)
        STATS.embed_inputs.append(rendered)
        data.append({"object": "embedding", "index": index, "embedding": _vector(rendered)})
    return {"object": "list", "data": data, "model": embed_model()}


def _vector(text: str) -> list[float]:
    digest = hashlib.sha256(text.encode()).digest()
    values = []
    while len(values) < EMBED_DIMENSIONS:
        for byte in digest:
            values.append((byte - 128) / 128)
            if len(values) == EMBED_DIMENSIONS:
                break
        digest = hashlib.sha256(digest).digest()
    return values


def rerank_body(payload: dict[str, Any]) -> dict[str, Any]:
    documents = payload.get("documents") or []
    query = str(payload.get("query") or "").lower()
    results = []
    for index, document in enumerate(documents):
        words = set(str(document).lower().split())
        score = float(len(words & set(query.split())))
        results.append({"index": index, "relevance_score": score})
    results.sort(key=lambda item: item["relevance_score"], reverse=True)
    return {"results": results}


def messages_body(payload: dict[str, Any]) -> dict[str, Any]:
    text = json.dumps({"sql": _shop_sql(), "steps": ["Mocked raw-schema SQL for the synthetic shop."]})
    return {
        "content": [{"type": "text", "text": text}],
        "model": chat_model(),
        "role": "assistant",
        "usage": {"input_tokens": 5, "output_tokens": 7},
    }


def _forward(url: str, payload: dict[str, Any], headers: dict[str, str]) -> tuple[int, bytes]:
    STATS.forwarded += 1
    request = Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=120) as response:
            return response.status, response.read()
    except HTTPError as exc:
        body = _redact(exc.read().decode(errors="replace")).encode()
        return exc.code, body


def _gemini_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Drop NVIDIA-only fields and pin the store dimension."""
    body: dict[str, Any] = {
        "model": embed_model(),
        "input": payload.get("input"),
        "dimensions": EMBED_DIMENSIONS,
    }
    encoding = payload.get("encoding_format")
    if isinstance(encoding, str) and encoding:
        body["encoding_format"] = encoding
    return body


def _unit(values: list[float]) -> list[float]:
    """L2-normalize. ``gemini-embedding-001`` only does this itself at 3072-d."""
    square = sum(value * value for value in values)
    if square <= 0.0:
        return values
    scale = square ** 0.5
    return [value / scale for value in values]


def _coerce_index(item: dict[str, Any], position: int) -> int:
    """Fill the index Gemini omits. An index it did send is kept."""
    if "index" not in item or item["index"] is None:
        return position
    value = item["index"]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Gemini embedding index is not a number.")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError("Gemini embedding index is not an integer.")
    return int(value)


def repair_gemini_embedding_payload(
    payload: dict[str, Any], *, expected_dimensions: int
) -> dict[str, Any]:
    """Make a Gemini embeddings body acceptable to ``embed_texts``.

    Raises ``ValueError`` when the vectors are not ``expected_dimensions``
    long or the indices, after filling gaps, are not ``0 .. n-1``.
    """
    data = payload.get("data")
    if not isinstance(data, list) or not data:
        raise ValueError("Gemini embedding response has no data array.")
    repaired: list[dict[str, Any]] = []
    for position, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError("Gemini embedding response has a non-object data item.")
        vector = item.get("embedding")
        if (
            not isinstance(vector, list)
            or not vector
            or not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in vector)
        ):
            raise ValueError("Gemini embedding response has a vector that is not a list of numbers.")
        if len(vector) != expected_dimensions:
            raise ValueError(
                f"Gemini returned a {len(vector)}-d vector and the ontology store "
                f"column is {expected_dimensions}-d. gemini-embedding-001 accepts "
                "128 to 3072 via the dimensions field. Reset the ontology store "
                "before changing that column."
            )
        values = [float(value) for value in vector]
        if expected_dimensions != 3072:
            values = _unit(values)
        repaired.append({**item, "index": _coerce_index(item, position), "embedding": values})
    indices = sorted(entry["index"] for entry in repaired)
    if indices != list(range(len(repaired))):
        raise ValueError(
            f"Gemini embedding indices are {indices}, expected 0 through {len(repaired) - 1}."
        )
    return {**payload, "data": repaired}


def repair_gemini_embeddings(body: bytes) -> bytes:
    payload = json.loads(body.decode())
    repaired = repair_gemini_embedding_payload(payload, expected_dimensions=EMBED_DIMENSIONS)
    return json.dumps(repaired).encode()


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode() or "{}")
        except json.JSONDecodeError:
            self._send(400, b'{"error":"invalid json"}')
            return
        path = self.path.split("?", 1)[0].rstrip("/")
        try:
            status, body = self._route(path, payload)
        except Exception as exc:
            status, body = 502, json.dumps({"error": _redact(str(exc))}).encode()
        self._send(status, body)

    def _route(self, path: str, payload: dict[str, Any]) -> tuple[int, bytes]:
        if path.endswith("/embeddings"):
            STATS.embed += 1
            if mock_models():
                return 200, json.dumps(embedding_body(payload)).encode()
            key = os.environ.get("GEMINI_API_KEY", "").strip()
            status, body = _forward(
                "https://generativelanguage.googleapis.com/v1beta/openai/embeddings",
                _gemini_payload(payload),
                {"content-type": "application/json", "authorization": f"Bearer {key}"},
            )
            if status != 200:
                return status, body
            try:
                return 200, repair_gemini_embeddings(body)
            except (ValueError, json.JSONDecodeError) as exc:
                return 400, json.dumps({"error": _redact(str(exc))}).encode()
        if path.endswith("/chat/completions"):
            STATS.chat += 1
            if mock_models():
                body = chat_completion(payload)
                note_usage(str(payload.get("model") or ""), body)
                return 200, json.dumps(body).encode()
            url, bare = completion_target(str(payload.get("model") or ""))
            payload = {**payload, "model": bare}
            key_name = "GEMINI_API_KEY" if provider_of_model(bare) == "gemini" else "ANTHROPIC_API_KEY"
            key = os.environ.get(key_name, "").strip()
            status, raw = _forward(
                url,
                payload,
                {"content-type": "application/json", "authorization": f"Bearer {key}"},
            )
            if status == 200:
                try:
                    note_usage(bare, json.loads(raw.decode()))
                except (UnicodeDecodeError, json.JSONDecodeError, TypeError):
                    pass
            return status, raw
        if path.endswith("/rerank") or path.endswith("/reranking") or path.endswith("/ranking"):
            STATS.rerank += 1
            return 200, json.dumps(rerank_body(payload)).encode()
        if path.endswith("/messages"):
            STATS.messages += 1
            if mock_models():
                body = messages_body(payload)
                note_usage(str(body.get("model") or ""), body)
                return 200, json.dumps(body).encode()
            key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
            return _forward(
                "https://api.anthropic.com/v1/messages",
                payload,
                {
                    "content-type": "application/json",
                    "x-api-key": key,
                    "anthropic-version": os.environ.get("ANTHROPIC_VERSION", "2023-06-01"),
                },
            )
        return 404, b'{"error":"not found"}'

    def _send(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def ensure_bridge() -> str:
    """Start the bridge once. Returns the OpenAI-style base URL."""
    global _started
    with _lock:
        if not _started:
            server = ThreadingHTTPServer(("127.0.0.1", BRIDGE_PORT), _Handler)
            thread = threading.Thread(target=server.serve_forever, name="model-bridge", daemon=True)
            thread.start()
            _started = True
    return bridge_base()


def configure_library() -> str:
    """Point Auto Ontology at this bridge. Returns ``mock``, ``live``, or ``off``.

    Module-level constants inside the library are copied again when those
    modules were already imported, which happens in tests.
    """
    mock = mock_models()
    anthropic = bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())
    gemini = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    from chat_provider import chat_provider

    chat_ready = gemini if chat_provider() == "gemini" else anthropic
    if not mock and not (gemini and chat_ready):
        return "off"
    base = ensure_bridge()
    install_chat_hooks()
    model = library_model_name()
    if mock:
        chat_key = "local-mock"
    elif anthropic:
        chat_key = os.environ["ANTHROPIC_API_KEY"].strip()
    else:
        chat_key = os.environ["GEMINI_API_KEY"].strip()
    embed_key = "local-mock" if mock else os.environ["GEMINI_API_KEY"].strip()
    for prefix in ("REASONING", "NON_REASONING", "DEFAULT_MODELS"):
        os.environ[f"{prefix}_API_KEY"] = chat_key
        os.environ[f"{prefix}_ENDPOINT"] = base
        os.environ[f"{prefix}_MODEL"] = model
    os.environ["EMBED_API_KEY"] = embed_key
    os.environ["EMBED_ENDPOINT"] = base
    os.environ["EMBED_MODEL"] = embed_model()
    os.environ["RERANK_API_KEY"] = "local-rerank"
    os.environ["RERANK_ENDPOINT"] = f"{base}/rerank"
    os.environ["RERANK_MODEL"] = "local-rerank"
    _patch_imported(base, model, chat_key, embed_key)
    return "mock" if mock else "live"


def _patch_imported(base: str, model: str, chat_key: str, embed_key: str) -> None:
    import sys

    llm = sys.modules.get("auto_ontology.utils.llm_invoke")
    if llm is not None:
        llm._API_KEY = chat_key
        llm._BASE_URL = base
        llm._MODEL_NAME = model
        llm._NON_REASONING_API_KEY = chat_key
        llm._NON_REASONING_BASE_URL = base
        llm._NON_REASONING_MODEL_NAME = model
    embed = sys.modules.get("auto_ontology.utils.embedding")
    if embed is not None:
        embed._EMBED_API_KEY = embed_key
        embed._EMBED_ENDPOINT = base
        embed._EMBED_MODEL = embed_model()
    rerank = sys.modules.get("auto_ontology.utils.rerank")
    if rerank is not None:
        rerank._RERANK_API_KEY = "local-rerank"
        rerank._RERANK_ENDPOINT = f"{base}/rerank"
        rerank._RERANK_MODEL = "local-rerank"
