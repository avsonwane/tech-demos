"""The database being explored: bundled SQLite, or a read-only Postgres source."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any

from pgurl import with_read_only
from shop import build_database, schema_ddl, table_names

APP_ROOT = Path(__file__).parent
SQLITE_PATH = Path(os.environ.get("LENS_DB", APP_ROOT / "data" / "shop.sqlite"))


def sqlite_path() -> Path:
    if not SQLITE_PATH.exists():
        build_database(SQLITE_PATH)
    return SQLITE_PATH


def source_database_url() -> str:
    return os.environ.get("SOURCE_DATABASE_URL", "").strip()


def store_database_url() -> str:
    return os.environ.get("ONTOLOGY_STORE_URL", "").strip()


def postgres_configured() -> bool:
    return bool(source_database_url() and store_database_url())


def read_only_source_url() -> str:
    return with_read_only(source_database_url())


def schema_view() -> dict[str, Any]:
    if postgres_configured() and os.environ.get("LENS_FORCE_SAMPLE") != "1":
        return _postgres_schema(read_only_source_url())
    path = sqlite_path()
    return {"ddl": schema_ddl(path), "tables": table_names(path), "engine": "sqlite"}


def _postgres_schema(url: str) -> dict[str, Any]:
    from auto_ontology.connectors.registry import create_connector

    database = create_connector(url)
    try:
        tables = database.get_tables()
        columns = database.get_columns()
        keys = database.get_fks()
    finally:
        database.close()
    def qualified(schema: object, name: object) -> str:
        if schema in (None, "", "public"):
            return str(name)
        return f"{schema}.{name}"

    names = sorted({qualified(row.table_schema, row.table_name) for row in tables.itertuples(index=False)})
    by_table: dict[str, list[str]] = {name: [] for name in names}
    for row in columns.itertuples(index=False):
        name = qualified(row.table_schema, row.table_name)
        if name in by_table:
            by_table[name].append(f"    {row.column_name} {row.data_type}")
    blocks = []
    for name in names:
        body = ",\n".join(by_table[name])
        blocks.append(f"CREATE TABLE {name} (\n{body}\n);")
    if not keys.empty:
        lines = [
            "-- "
            + qualified(row.table_schema, row.table_name)
            + f".{row.column_name} -> "
            + qualified(row.referenced_schema, row.referenced_table)
            + f".{row.referenced_column}"
            for row in keys.itertuples(index=False)
        ]
        blocks.append("\n".join(lines))
    return {"ddl": "\n\n".join(blocks), "tables": names, "engine": "postgres"}


def load_synthetic_postgres(url: str) -> None:
    """Copy the bundled shop into *url*. *url* must be writable. Not the read-only handle."""
    import psycopg

    temporary = Path("/tmp/lens-synthetic-shop.sqlite")
    build_database(temporary)
    sqlite = sqlite3.connect(temporary)
    try:
        with psycopg.connect(url, autocommit=True) as connection:
            connection.execute(
                "DROP TABLE IF EXISTS t_ord_ln, t_ord_hdr, cust_mstr, wh_reg, geo_dim CASCADE"
            )
            for table in ("geo_dim", "wh_reg", "cust_mstr", "t_ord_hdr", "t_ord_ln"):
                row = sqlite.execute(
                    "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
                    (table,),
                ).fetchone()
                connection.execute(row[0])
            for table in ("geo_dim", "wh_reg", "cust_mstr", "t_ord_hdr", "t_ord_ln"):
                rows = sqlite.execute(f"SELECT * FROM {table}").fetchall()
                if not rows:
                    continue
                width = len(rows[0])
                placeholders = ", ".join(["%s"] * width)
                with connection.cursor() as cursor:
                    cursor.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)
    finally:
        sqlite.close()
