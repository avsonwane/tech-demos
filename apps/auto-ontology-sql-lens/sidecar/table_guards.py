"""Keep empty tables from aborting Auto Ontology's per-table compile.

``probe_ascending_distinct_values`` runs ``SELECT DISTINCT`` and then reads
``df.iloc[:, 0]``. The Postgres connector builds that frame with
``pd.DataFrame(rows)``. Zero rows is an empty list, so the frame has no
columns, and the indexer raises ``IndexError: single positional indexer is
out-of-bounds``. That line sits outside the function's try, so the whole
table is logged as ``Unexpected error processing table`` and gets no term.

The library is not modified. This module wraps the probe and the table
worker in the running process.
"""

from __future__ import annotations

import threading
from typing import Any

from pgurl import with_read_only

_installed = False
_lock = threading.Lock()
_local = threading.local()
_shapes: dict[tuple[str, str], str] = {}
_skipped: list[dict[str, str]] = []


def skipped_tables() -> list[dict[str, str]]:
    with _lock:
        return [dict(item) for item in _skipped]


def reset_skipped() -> None:
    with _lock:
        _skipped.clear()


def hard_skip_count() -> int:
    """Tables that produced no term even after the sample-free retry."""
    return sum(1 for item in skipped_tables() if item["reason"].startswith("skipped"))


def _note(schema: str, table: str, reason: str) -> None:
    label = f"{schema}.{table}" if schema else table
    with _lock:
        _skipped[:] = [item for item in _skipped if item["table"] != label]
        _skipped.append({"table": label, "reason": reason})


def set_shapes(rows: list[dict[str, str]]) -> None:
    global _shapes
    _shapes = {(row["schema"], row["table"]): row["reason"] for row in rows}


def _reason_for(table: dict[str, Any]) -> str | None:
    schema = str(table.get("schema_name") or "public")
    name = str(table.get("name") or "")
    return _shapes.get((schema, name))


def classify_source_tables(url: str) -> list[dict[str, str]]:
    """Read-only scan: empty tables and tables whose columns are all null.

    A table with rows and a single repeated value is not listed. That shape
    does not hit the indexer bug.
    """
    import psycopg
    from psycopg import sql

    found: list[dict[str, str]] = []
    with psycopg.connect(with_read_only(url)) as connection:
        tables = connection.execute(
            """
            SELECT n.nspname, c.relname
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
              AND n.nspname NOT LIKE 'pg_%'
              AND c.relkind IN ('r', 'p', 'v', 'm')
              AND c.relispartition = false
              AND has_table_privilege(c.oid, 'SELECT')
            ORDER BY 1, 2
            """
        ).fetchall()
        columns: dict[tuple[str, str], list[str]] = {}
        for schema, table, column in connection.execute(
            """
            SELECT table_schema, table_name, column_name
            FROM information_schema.columns
            WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
            ORDER BY table_schema, table_name, ordinal_position
            """
        ):
            columns.setdefault((schema, table), []).append(column)
        for schema, table in tables:
            ident = sql.Identifier(schema, table)
            has_row = connection.execute(
                sql.SQL("SELECT EXISTS (SELECT 1 FROM {} LIMIT 1)").format(ident)
            ).fetchone()[0]
            if not has_row:
                found.append({"schema": schema, "table": table, "reason": "empty table"})
                continue
            names = columns.get((schema, table), [])
            if not names:
                found.append({"schema": schema, "table": table, "reason": "no columns"})
                continue
            present = sql.SQL(" OR ").join(
                sql.SQL("{} IS NOT NULL").format(sql.Identifier(column)) for column in names
            )
            has_value = connection.execute(
                sql.SQL("SELECT EXISTS (SELECT 1 FROM {} WHERE {} LIMIT 1)").format(ident, present)
            ).fetchone()[0]
            if not has_value:
                found.append({"schema": schema, "table": table, "reason": "all-null columns"})
    return found


class _SlotUse:
    """Forward one commit slot, and remember that it was entered."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.entered = False

    def __enter__(self) -> None:
        self.entered = True
        if self.inner is not None:
            self.inner.__enter__()

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> Any:
        if self.inner is None:
            return None
        return self.inner.__exit__(exc_type, exc, tb)


def install_table_guards() -> None:
    """Wrap the library once so an empty probe cannot abort a table."""
    global _installed
    if _installed:
        return
    import auto_ontology.semantic.pipeline as pipeline
    import auto_ontology.semantic.semantic_fk as semantic_fk
    import auto_ontology.semantic.visit_enter as visit_enter

    original_probe = visit_enter.probe_ascending_distinct_values
    original_profile = visit_enter.calculate_columns_profiling
    original_process = visit_enter.process_table

    def probe(*args: Any, **kwargs: Any) -> Any:
        try:
            return original_probe(*args, **kwargs)
        except IndexError as exc:
            if "positional indexer" not in str(exc):
                raise
            return None

    def profile(*args: Any, **kwargs: Any) -> Any:
        if getattr(_local, "omit", False):
            return {}
        return original_profile(*args, **kwargs)

    def process(table: dict[str, Any], ctx: dict[str, Any], *args: Any, **kwargs: Any) -> Any:
        schema = str(table.get("schema_name") or "public")
        name = str(table.get("name") or "")
        reason = _reason_for(table)
        # A failed attempt that already took its commit turn must not enter
        # that slot again. The retry writes under the process-local lock.
        slot = _SlotUse(kwargs.get("commit_slot"))

        def attempt(samples_off: bool) -> Any:
            call = dict(kwargs)
            if samples_off:
                call["probe_distinct_values"] = False
                call["probe_key_values"] = False
            if slot.entered:
                call["commit_slot"] = None
            elif kwargs.get("commit_slot") is not None:
                call["commit_slot"] = slot
            _local.omit = samples_off
            try:
                return original_process(table, ctx, *args, **call)
            finally:
                _local.omit = False

        if reason:
            _note(schema, name, reason)
        try:
            return attempt(samples_off=reason is not None)
        except Exception as exc:
            _note(schema, name, f"sample values off after {type(exc).__name__}")
            try:
                return attempt(samples_off=True)
            except Exception as exc2:
                _note(schema, name, f"skipped: {type(exc2).__name__}")
                from auto_ontology.semantic.models import ProcessTableResult

                return ProcessTableResult()

    visit_enter.probe_ascending_distinct_values = probe
    semantic_fk.probe_ascending_distinct_values = probe
    visit_enter.calculate_columns_profiling = profile
    visit_enter.process_table = process
    pipeline.process_table = process
    _installed = True
