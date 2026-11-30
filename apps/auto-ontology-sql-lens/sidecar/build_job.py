"""Run Auto Ontology ingest and ``run_semantic_compilation`` on the source database."""

from __future__ import annotations

import threading
from typing import Any

from migrate_store import migrate
from model_bridge import configure_library
from pgurl import apply_store_env
from sample_policy import apply_compile_policy, restore_compile_policy
from source_db import read_only_source_url, store_database_url

_lock = threading.Lock()
_redaction_installed = False


def install_log_redaction() -> None:
    """Strip database URLs from Auto Ontology log lines. They can carry a password."""
    global _redaction_installed
    if _redaction_installed:
        return
    import logging
    import re

    pattern = re.compile(r"postgres(?:ql)?://\S+")

    class _Redact(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:
            if isinstance(record.msg, str):
                record.msg = pattern.sub("postgresql://[redacted]", record.msg)
            if isinstance(record.args, tuple):
                record.args = tuple(
                    pattern.sub("postgresql://[redacted]", item) if isinstance(item, str) else item
                    for item in record.args
                )
            return True

    logging.getLogger("auto_ontology").addFilter(_Redact())
    logging.getLogger("psycopg").addFilter(_Redact())
    _redaction_installed = True
_worker: threading.Thread | None = None
_status: dict[str, Any] = {
    "state": "idle",
    "stage": "",
    "stages": [],
    "error": None,
    "omit_sample_values": False,
}


def status() -> dict[str, Any]:
    with _lock:
        return {
            "state": _status["state"],
            "stage": _status["stage"],
            "stages": list(_status["stages"]),
            "error": _status["error"],
            "omit_sample_values": _status["omit_sample_values"],
        }


def _set(state: str, stage: str, error: str | None = None) -> None:
    with _lock:
        _status["state"] = state
        _status["stage"] = stage
        if stage and (not _status["stages"] or _status["stages"][-1] != stage):
            _status["stages"].append(stage)
        if error is not None:
            _status["error"] = error


def redact(text: str) -> str:
    from model_bridge import _redact
    import re

    cleaned = _redact(text)
    cleaned = re.sub(r"postgres(?:ql)?://\S+", "postgresql://[redacted]", cleaned)
    return cleaned[:2000]


def start(omit_sample_values: bool) -> bool:
    """Start a build if one is not already running. Returns False when busy."""
    global _worker
    with _lock:
        if _status["state"] == "running":
            return False
        _status.update(
            {
                "state": "running",
                "stage": "Starting",
                "stages": ["Starting"],
                "error": None,
                "omit_sample_values": omit_sample_values,
            }
        )
        _worker = threading.Thread(target=_guarded, args=(omit_sample_values,), name="ontology-build", daemon=True)
        _worker.start()
        return True


def run_blocking(omit_sample_values: bool = False) -> None:
    """Build on the calling thread. Used by the proof test."""
    with _lock:
        _status.update(
            {
                "state": "running",
                "stage": "Starting",
                "stages": ["Starting"],
                "error": None,
                "omit_sample_values": omit_sample_values,
            }
        )
    _guarded(omit_sample_values)
    current = status()
    if current["state"] == "error":
        raise RuntimeError(current["error"] or "build failed")


def _guarded(omit_sample_values: bool) -> None:
    try:
        _execute(omit_sample_values)
    except Exception as exc:
        _set("error", "Failed", redact(f"{type(exc).__name__}: {exc}"))
    finally:
        restore_compile_policy()


def _execute(omit_sample_values: bool) -> None:
    install_log_redaction()
    mode = configure_library()
    if mode == "off":
        raise RuntimeError(
            "Set ANTHROPIC_API_KEY and GEMINI_API_KEY. LENS_MOCK_MODELS=1 runs the same pipeline against a local mock."
        )
    store = store_database_url()
    if not store:
        raise RuntimeError("ONTOLOGY_STORE_URL is not set.")
    _set("running", "Migrating the ontology store")
    apply_store_env(store)
    migrate(store)

    import os

    os.environ["CONNECTION_STRINGS"] = read_only_source_url()
    from auto_ontology.connectors.registry import create_connector, invalidate_connectors_cache

    invalidate_connectors_cache()
    apply_compile_policy(omit_sample_values)

    _set("running", "Reading the source catalog")
    connector = create_connector(read_only_source_url())
    try:
        from auto_ontology.catalog.ingest import ingest_catalog
        from auto_ontology.semantic.compile import run_semantic_compilation

        ingest_catalog(connector)
        _set("running", "Compiling terms, joins, and metrics")
        run_semantic_compilation(connector.database_name)
    finally:
        connector.close()
    _set("done", "Ontology compiled")
