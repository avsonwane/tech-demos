"""Ontology panel: live joins from Auto Ontology, semantic layer when compiled."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path
from typing import Any

from shop import sqlite_url

FIXTURE = Path(__file__).parent / "fixtures" / "ontology.json"
LIBRARY = f"auto-ontology-server {version('auto-ontology-server')}"


def _join_key(from_table: str, from_column: str, to_table: str, to_column: str) -> str:
    return f"{from_table}.{from_column}->{to_table}.{to_column}"


def library_joins(path: Path) -> list[dict[str, str]]:
    """Foreign keys as Auto Ontology's SQLite connector reports them."""
    from auto_ontology.connectors.registry import create_connector

    database = create_connector(sqlite_url(path))
    try:
        frame = database.get_fks()
    finally:
        database.close()
    joins: list[dict[str, str]] = []
    for row in frame.itertuples(index=False):
        joins.append(
            {
                "from_table": str(row.table_name),
                "from_column": str(row.column_name),
                "to_table": str(row.referenced_table),
                "to_column": str(row.referenced_column),
            }
        )
    joins.sort(key=lambda item: (item["from_table"], item["from_column"], item["to_table"]))
    return joins


@lru_cache(maxsize=1)
def _recorded() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text())


def connector_joins(url: str) -> tuple[list[dict[str, str]], str]:
    """Foreign keys as the connector for *url* reports them, plus the method name."""
    from auto_ontology.connectors.registry import create_connector

    database = create_connector(url)
    try:
        frame = database.get_fks()
        origin = f"{type(database).__module__}.{type(database).__name__}.get_fks"
    finally:
        database.close()
    joins: list[dict[str, str]] = []
    for row in frame.itertuples(index=False):
        joins.append(
            {
                "from_table": str(row.table_name),
                "from_column": str(row.column_name),
                "to_table": str(row.referenced_table),
                "to_column": str(row.referenced_column),
            }
        )
    joins.sort(key=lambda item: (item["from_table"], item["from_column"], item["to_table"]))
    return joins, origin


def _compiled_layer() -> dict[str, Any] | None:
    """Terms, synonyms, and SQL metrics from a compiled Auto Ontology store."""
    if not os.environ.get("POSTGRES_USER"):
        return None
    try:
        from auto_ontology.dal.sql_attributes import list_sql_attributes
        from auto_ontology.dal.terms import (
            fetch_all_terms,
            fetch_all_terms_and_attributes,
            semantic_layer_calculated,
        )
    except Exception:
        return None
    try:
        if not semantic_layer_calculated():
            return None
        _terms, attributes = fetch_all_terms_and_attributes()
        grouped: dict[str, dict[str, Any]] = {}
        for attr in attributes:
            term_name = str(attr.get("term_name") or "")
            bucket = grouped.setdefault(term_name, {"table": str(attr.get("table_name") or ""), "columns": []})
            bucket["columns"].append(
                {
                    "column": str(attr.get("source_column") or attr.get("column_name") or ""),
                    "label": str(attr.get("name") or ""),
                }
            )
        terms = []
        for row in fetch_all_terms():
            name = str(row.get("name") or "")
            extra = grouped.get(name, {"table": "", "columns": []})
            raw_synonyms = row.get("synonyms") or []
            if isinstance(raw_synonyms, str):
                raw_synonyms = [raw_synonyms]
            terms.append(
                {
                    "name": name,
                    "table": extra["table"],
                    "description": row.get("description") or "",
                    "synonyms": [item for item in raw_synonyms if item],
                    "columns": extra["columns"],
                }
            )
        metrics = []
        for row in list_sql_attributes():
            metrics.append(
                {
                    "name": row.get("name") or "",
                    "term": row.get("term_name") or "",
                    "purpose": row.get("description") or "",
                    "synonyms": [],
                    "sql": row.get("sql") or row.get("expression") or "",
                }
            )
    except Exception:
        return None
    return {"terms": terms, "metrics": metrics}


def _assemble(joins: list[dict[str, str]], joins_from: str, recorded_notes: bool) -> dict[str, Any]:
    notes = _recorded()["join_notes"] if recorded_notes else {}
    annotated = []
    for edge in joins:
        note = notes.get(
            _join_key(edge["from_table"], edge["from_column"], edge["to_table"], edge["to_column"]),
            {},
        )
        annotated.append(
            {
                **edge,
                "note": note.get("note") or ("Declared foreign key." if not recorded_notes else ""),
                "valid_for": note.get("valid_for", ""),
            }
        )
    compiled = _compiled_layer()
    if compiled is not None and not recorded_notes:
        terms = compiled["terms"]
        metrics = compiled["metrics"]
        source = "compiled"
        detail = (
            "Terms, metrics, and synonyms were read from the store "
            "run_semantic_compilation wrote. Joins were read from the source connector."
        )
    elif recorded_notes:
        terms = _recorded()["terms"]
        metrics = _recorded()["metrics"]
        source = "recorded"
        detail = (
            "Joins were read live by Auto Ontology's SQLite connector. "
            "Terms, metrics, and synonyms are a recorded semantic layer because "
            "the graph has not been compiled in this process."
        )
    else:
        terms = []
        metrics = []
        source = "pending"
        detail = "The source joins are live. Terms, metrics, and synonyms appear after Build ontology."
    synonyms = [{"term": term["name"], "aliases": list(term.get("synonyms") or [])} for term in terms]
    return {
        "source": source,
        "detail": detail,
        "library": LIBRARY,
        "joins_from": joins_from,
        "terms": terms,
        "joins": annotated,
        "metrics": metrics,
        "synonyms": synonyms,
    }


def ontology_view(path: Path) -> dict[str, Any]:
    from source_db import postgres_configured, read_only_source_url

    if postgres_configured() and os.environ.get("LENS_FORCE_SAMPLE") != "1":
        joins, origin = connector_joins(read_only_source_url())
        return _assemble(joins, origin, recorded_notes=False)
    return _assemble(library_joins(path), "auto_ontology.connectors.sqlite.SQLiteDatabase.get_fks", recorded_notes=True)
