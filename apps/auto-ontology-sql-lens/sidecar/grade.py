"""Run a SELECT on the sample database and compare it to a known answer.

Uses Auto Ontology's SQLite connector for the execution. No model calls.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

from shop import sqlite_url


def guard_select(sql: str, dialect: str = "sqlite") -> str | None:
    """Reject anything that is not a single read-only query. Returns an error string."""
    text = (sql or "").strip()
    if not text:
        return "No SQL."
    try:
        trees = sqlglot.parse(text, read=dialect)
    except sqlglot.errors.SqlglotError as exc:
        return f"SQL could not be parsed: {exc}"
    if len(trees) != 1 or trees[0] is None:
        return "SQL must be one statement."
    if not isinstance(trees[0], exp.Query):
        return "Only a single SELECT is allowed."
    return None


def _plain(value: Any) -> Any:
    if value is None:
        return None
    if hasattr(value, "item") and not isinstance(value, (bytes, str)):
        try:
            value = value.item()
        except Exception:
            pass
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value


def execute_on(url: str, sql: str, dialect: str = "sqlite") -> dict[str, Any]:
    """Execute one SELECT through Auto Ontology's connector for *url*."""
    rejected = guard_select(sql, dialect)
    if rejected:
        return {"columns": [], "rows": [], "error": rejected}
    from auto_ontology.connectors.registry import create_connector

    database = create_connector(url)
    try:
        if getattr(database, "supports_read_only", False):
            frame = database.execute(sql, read_only=True)
        else:
            frame = database.execute(sql)
    except Exception as exc:
        return {"columns": [], "rows": [], "error": f"{type(exc).__name__}: {exc}"}
    finally:
        database.close()
    columns = [str(column) for column in frame.columns]
    rows = [[_plain(cell) for cell in row] for row in frame.itertuples(index=False, name=None)]
    return {"columns": columns, "rows": rows, "error": None}


def execute_select(path: Path, sql: str) -> dict[str, Any]:
    """Execute one SELECT on the bundled SQLite database."""
    return execute_on(sqlite_url(path), sql, "sqlite")


def _norm_cell(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return round(float(value), 2)
    text = str(value).strip()
    try:
        if text and set(text) <= set("0123456789.-"):
            return round(float(text), 2)
    except ValueError:
        pass
    return text


def _signature(result: dict[str, Any]) -> list[tuple[Any, ...]]:
    signed = [tuple(_norm_cell(cell) for cell in row) for row in result["rows"]]
    return sorted(signed, key=lambda row: tuple("" if cell is None else str(cell) for cell in row))


def grade(path: Path, sql: str, gold_sql: str) -> dict[str, Any]:
    """Execute ``sql`` and mark it against ``gold_sql``. Column names are ignored."""
    actual = execute_select(path, sql)
    if actual["error"]:
        return {**actual, "correct": False, "marker": "incorrect"}
    expected = execute_select(path, gold_sql)
    if expected["error"]:
        raise RuntimeError(f"Known-good SQL failed: {expected['error']}")
    correct = _signature(actual) == _signature(expected)
    return {**actual, "correct": correct, "marker": "correct" if correct else "incorrect"}
