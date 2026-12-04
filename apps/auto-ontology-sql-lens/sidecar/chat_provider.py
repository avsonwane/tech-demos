"""Which chat model writes SQL.

Embeddings stay on ``gemini-embedding-001``. Only the chat provider changes.

``CHAT_PROVIDER`` defaults to ``anthropic``. ``gemini`` uses Google's
OpenAI-compatible chat endpoint and the same ``GEMINI_API_KEY`` as embeddings.
The default Gemini chat model is the current Pro-tier id. Set
``GEMINI_CHAT_MODEL=gemini-3.8-flash`` for the cheaper Flash-tier model.
"""

from __future__ import annotations

import os
import sys
import threading
from typing import Any

DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-4-5"
# Gemini 3.1 Pro preview is the current Pro-tier model (4 Dec 2026).
# gemini-3-pro-preview was shut down 9 Mar 2026.
DEFAULT_GEMINI_CHAT_MODEL = "gemini-3.1-pro-preview"
# Current stable Flash-tier model. Cheaper than Pro. Not the default.
GEMINI_FLASH_CHAT_MODEL = "gemini-3.8-flash"

GEMINI_CHAT_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
ANTHROPIC_CHAT_URL = "https://api.anthropic.com/v1/chat/completions"

_local = threading.local()
_usage_lock = threading.Lock()
_usage = {"anthropic": [0, 0], "gemini": [0, 0]}
_hooks_installed = False


def chat_provider() -> str:
    """``anthropic`` or ``gemini``. Anything else stays on Anthropic."""
    value = os.environ.get("CHAT_PROVIDER", "anthropic").strip().lower()
    if value == "gemini":
        return "gemini"
    return "anthropic"


def anthropic_model() -> str:
    value = os.environ.get("ANTHROPIC_MODEL", DEFAULT_ANTHROPIC_MODEL).strip()
    return value or DEFAULT_ANTHROPIC_MODEL


def gemini_chat_model() -> str:
    value = os.environ.get("GEMINI_CHAT_MODEL", DEFAULT_GEMINI_CHAT_MODEL).strip()
    return value or DEFAULT_GEMINI_CHAT_MODEL


def model_for(provider: str) -> str:
    if provider == "gemini":
        return gemini_chat_model()
    return anthropic_model()


def active_chat_model() -> str:
    return model_for(chat_provider())


def library_model_name() -> str:
    """Auto Ontology selects ChatOpenAI only when the id starts with ``openai/``."""
    return f"openai/{active_chat_model()}"


def provider_of_model(model: str) -> str:
    bare = model.removeprefix("openai/").strip().lower()
    if bare.startswith("gemini"):
        return "gemini"
    return "anthropic"


def completion_target(model: str) -> tuple[str, str]:
    """OpenAI-compatible chat URL and the model id to send upstream."""
    bare = model.removeprefix("openai/").strip()
    if provider_of_model(bare) == "gemini":
        return GEMINI_CHAT_URL, bare
    return ANTHROPIC_CHAT_URL, bare


def usage_pair(body: dict[str, Any]) -> tuple[int | None, int | None]:
    usage = body.get("usage") if isinstance(body, dict) else None
    if not isinstance(usage, dict):
        return None, None

    def _as_int(value: Any) -> int | None:
        if isinstance(value, bool) or value is None:
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return None

    return (
        _as_int(usage.get("input_tokens", usage.get("prompt_tokens"))),
        _as_int(usage.get("output_tokens", usage.get("completion_tokens"))),
    )


def note_usage(model: str, body: dict[str, Any]) -> None:
    incoming, outgoing = usage_pair(body)
    if incoming is None and outgoing is None:
        return
    provider = provider_of_model(model)
    with _usage_lock:
        bucket = _usage[provider]
        bucket[0] += incoming or 0
        bucket[1] += outgoing or 0


def provider_tokens(provider: str) -> tuple[int, int]:
    with _usage_lock:
        bucket = _usage.get(provider) or [0, 0]
        return bucket[0], bucket[1]


def forced_library_model() -> str | None:
    """Thread-local model for a compare side. ``None`` uses the env provider."""
    value = getattr(_local, "model", None)
    return value if isinstance(value, str) and value else None


class use_chat_provider:
    """Pin this thread's Auto Ontology chat model without changing the process env."""

    def __init__(self, provider: str) -> None:
        self.provider = "gemini" if provider == "gemini" else "anthropic"

    def __enter__(self) -> str:
        self._previous = getattr(_local, "model", None)
        _local.model = f"openai/{model_for(self.provider)}"
        return self.provider

    def __exit__(self, *_exc: object) -> None:
        _local.model = self._previous


def install_chat_hooks() -> None:
    """Make ``get_llm_client`` honor :func:`forced_library_model` on this thread.

    The library binds ``get_llm_client`` into other modules at import time, so
    those bindings are updated too. The library package is not modified on disk.
    """
    global _hooks_installed
    if _hooks_installed:
        return
    import auto_ontology.utils.llm_invoke as llm

    original_get = llm.get_llm_client
    original_nr = llm.get_non_reasoning_llm_client

    def wrapped_get(*args: Any, **kwargs: Any) -> Any:
        forced = forced_library_model()
        if forced:
            kwargs["model"] = forced
        return original_get(*args, **kwargs)

    def wrapped_nr(*args: Any, **kwargs: Any) -> Any:
        forced = forced_library_model()
        if forced:
            kwargs["model"] = forced
        return original_nr(*args, **kwargs)

    llm.get_llm_client = wrapped_get
    llm.get_non_reasoning_llm_client = wrapped_nr
    for module in list(sys.modules.values()):
        if module is None:
            continue
        try:
            names = list(vars(module))
        except Exception:
            continue
        for name in names:
            try:
                value = getattr(module, name)
            except Exception:
                continue
            if value is original_get:
                setattr(module, name, wrapped_get)
            elif value is original_nr:
                setattr(module, name, wrapped_nr)
    _hooks_installed = True
