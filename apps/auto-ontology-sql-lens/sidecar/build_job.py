"""Run Auto Ontology ingest and ``run_semantic_compilation`` on the source database."""

from __future__ import annotations

import logging
import threading
from typing import Any

from migrate_store import migrate
from model_bridge import configure_library
from pgurl import apply_store_env
from sample_policy import apply_compile_policy, restore_compile_policy
from source_db import read_only_source_url, store_database_url
from table_guards import (
    classify_source_tables,
    hard_skip_count,
    install_table_guards,
    reset_skipped,
    set_shapes,
    skipped_tables,
)

_lock = threading.Lock()
_redaction_installed = False


def install_log_redaction() -> None:
    """Strip database URLs from Auto Ontology log lines. They can carry a password."""
    global _redaction_installed
    if _redaction_installed:
        return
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
    "skipped": [],
}


def status() -> dict[str, Any]:
    with _lock:
        return {
            "state": _status["state"],
            "stage": _status["stage"],
            "stages": list(_status["stages"]),
            "error": _status["error"],
            "omit_sample_values": _status["omit_sample_values"],
            "skipped": [dict(item) for item in _status.get("skipped") or []],
        }


def _set(state: str, stage: str, error: str | None = None) -> None:
    with _lock:
        _status["state"] = state
        _status["stage"] = stage
        if stage and (not _status["stages"] or _status["stages"][-1] != stage):
            _status["stages"].append(stage)
        if error is not None:
            _status["error"] = error


def describe_compilation(
    tables: int,
    terms: int,
    embedded: int,
    notes: list[str],
    skipped: int = 0,
) -> str | None:
    """A user-facing error when a compile finished with too little written.

    Auto Ontology catches a per-table exception, logs it, and still returns.
    Embedding failures are also swallowed after a retry, so the graph can
    hold a handful of terms and no vectors while the caller is told it worked.
    ``skipped`` is the number of tables this app gave up on after a sample-free
    retry. Those are listed on their own and do not, by themselves, fail the
    build.
    """
    considered = max(tables - skipped, 0)
    problems: list[str] = []
    if considered and terms == 0:
        problems.append(f"Compilation wrote 0 terms for {considered} catalog tables.")
    elif considered >= 8 and terms * 2 < considered:
        problems.append(
            f"Compilation wrote {terms} terms for {considered} catalog tables. "
            "A table that raises is skipped, and the run still returns."
        )
    if terms and embedded == 0:
        problems.append(
            f"The store has {terms} terms and 0 embedding rows. "
            "Retrieve embeds the question and will fail until vectors are stored."
        )
    if notes:
        problems.append("Library warnings: " + " | ".join(notes[:6]))
    if not problems:
        return None
    problems.append("Reset the ontology store, then build again.")
    return " ".join(problems)


def compilation_counts() -> tuple[int, int, int]:
    """Catalog tables, terms, and semantic-layer embedding rows in the store."""
    import psycopg

    url = store_database_url()
    with psycopg.connect(url) as connection:
        tables = connection.execute("SELECT COUNT(*) FROM catalog_table").fetchone()[0]
        terms = connection.execute("SELECT COUNT(*) FROM term").fetchone()[0]
        present = connection.execute("SELECT to_regclass('vdb.semantic_layer')").fetchone()[0]
        embedded = 0
        if present:
            embedded = connection.execute(
                "SELECT COUNT(*) FROM vdb.semantic_layer WHERE embedding IS NOT NULL"
            ).fetchone()[0]
    return int(tables), int(terms), int(embedded)


def mark_reset() -> None:
    with _lock:
        _status.update(
            {
                "state": "idle",
                "stage": "Store reset",
                "stages": ["Store reset"],
                "error": None,
                "skipped": [],
            }
        )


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
                "skipped": [],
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
                "skipped": [],
            }
        )
    _guarded(omit_sample_values)
    current = status()
    if current["state"] == "error":
        raise RuntimeError(current["error"] or "build failed")


def _guarded(omit_sample_values: bool) -> None:
    notes: list[str] = []
    handler = _Capture(notes)
    logging.getLogger("auto_ontology").addHandler(handler)
    try:
        _execute(omit_sample_values)
        if status()["state"] == "running":
            problem = _compilation_problem(notes)
            if problem:
                _set("error", "Compilation incomplete", problem)
            else:
                tables, terms, embedded = compilation_counts()
                listed = len(skipped_tables())
                suffix = f", {listed} tables without sample values" if listed else ""
                _set(
                    "done",
                    f"Ontology compiled ({terms} terms, {tables} tables, {embedded} embeddings{suffix})",
                )
    except Exception as exc:
        _set("error", "Failed", redact(f"{type(exc).__name__}: {exc}"))
    finally:
        _remember_skipped()
        logging.getLogger("auto_ontology").removeHandler(handler)
        restore_compile_policy()


def _remember_skipped() -> None:
    with _lock:
        _status["skipped"] = skipped_tables()


class _Capture(logging.Handler):
    """Keep the warnings Auto Ontology logs instead of raising."""

    def __init__(self, notes: list[str]) -> None:
        super().__init__(level=logging.WARNING)
        self._notes = notes

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        interesting = (
            "inline embed" in message
            or "giving up after" in message
            or "Unexpected error processing table" in message
            or "Embedding endpoint returned" in message
            or "produced 0/" in message
        )
        if not interesting:
            return
        if record.exc_info and record.exc_info[1] is not None:
            message = f"{message}: {record.exc_info[1]}"
        self._notes.append(redact(message)[:400])


def _compilation_problem(notes: list[str]) -> str | None:
    try:
        tables, terms, embedded = compilation_counts()
    except Exception as exc:
        return redact(f"Could not read compilation counts: {type(exc).__name__}: {exc}")
    return describe_compilation(tables, terms, embedded, notes, skipped=hard_skip_count())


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
        _set("running", "Checking empty and all-null tables")
        reset_skipped()
        try:
            set_shapes(classify_source_tables(read_only_source_url()))
        except Exception:
            set_shapes([])
        install_table_guards()
        _set("running", "Compiling terms, joins, and metrics")
        run_semantic_compilation(connector.database_name)
    finally:
        connector.close()
