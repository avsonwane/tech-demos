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


def _compiled_layer() -> dict[str, Any] | None:
    """Terms, synonyms, and SQL metrics from a compiled Auto Ontology store."""
    if not os.environ.get("POSTGRES_USER"):
        return None
    try:
        from auto_ontology.dal.sql_attributes import list_sql_attributes
        from auto_ontology.dal.terms import fetch_all_terms, semantic_layer_calculated
    except Exception:
        return None
    try:
        if not semantic_layer_calculated():
            return None
        terms = []
        for row in fetch_all_terms():
            synonyms = [item for item in (row.get("synonyms") or []) if item]
            terms.append(
                {
                    "name": row.get("name") or "",
                    "table": "",
                    "description": row.get("description") or "",
                    "synonyms": synonyms,
                    "columns": [],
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


def ontology_view(path: Path) -> dict[str, Any]:
    notes = _recorded()["join_notes"]
    joins = []
    for edge in library_joins(path):
        note = notes.get(
            _join_key(edge["from_table"], edge["from_column"], edge["to_table"], edge["to_column"]),
            {},
        )
        joins.append({**edge, "note": note.get("note", ""), "valid_for": note.get("valid_for", "")})

    compiled = _compiled_layer()
    if compiled is not None:
        terms = compiled["terms"]
        metrics = compiled["metrics"]
        source = "compiled"
        detail = "Terms and metrics were read from the compiled Auto Ontology store."
    else:
        terms = _recorded()["terms"]
        metrics = _recorded()["metrics"]
        source = "recorded"
        detail = (
            "Joins were read live by Auto Ontology's SQLite connector. "
            "Terms, metrics, and synonyms are a recorded semantic layer because "
            "the graph has not been compiled in this process."
        )
    synonyms = [{"term": term["name"], "aliases": list(term.get("synonyms") or [])} for term in terms]
    return {
        "source": source,
        "detail": detail,
        "library": LIBRARY,
        "joins_from": "auto_ontology.connectors.sqlite.SQLiteDatabase.get_fks",
        "terms": terms,
        "joins": joins,
        "metrics": metrics,
        "synonyms": synonyms,
    }
