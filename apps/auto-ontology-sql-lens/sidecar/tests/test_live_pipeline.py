"""Full ingest + run_semantic_compilation against local Postgres.

Skipped unless LENS_LIVE_TEST=1. Model calls hit the in-process mock, not
Anthropic or Google. No API key is required or printed.
"""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("LENS_LIVE_TEST") != "1", reason="LENS_LIVE_TEST is not set")

SOURCE = "postgresql://postgres@127.0.0.1:5432/lens_source"
STORE = "postgresql://postgres@127.0.0.1:5432/lens_store"


def _reset_databases() -> None:
    import psycopg

    admin = psycopg.connect("postgresql://postgres@127.0.0.1:5432/postgres", autocommit=True)
    admin.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        "WHERE datname IN ('lens_source', 'lens_store') AND pid <> pg_backend_pid()"
    )
    admin.execute("DROP DATABASE IF EXISTS lens_source")
    admin.execute("DROP DATABASE IF EXISTS lens_store")
    admin.execute("CREATE DATABASE lens_source")
    admin.execute("CREATE DATABASE lens_store")
    admin.close()


def test_read_only_source_refuses_a_write():
    from pgurl import with_read_only
    from source_db import load_synthetic_postgres

    _reset_databases()
    load_synthetic_postgres(SOURCE)
    import psycopg

    with psycopg.connect(with_read_only(SOURCE)) as connection:
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            connection.execute("INSERT INTO geo_dim (reg_cd, reg_nm) VALUES ('X', 'Nope')")


def test_compilation_writes_terms_from_the_library():
    os.environ["LENS_MOCK_MODELS"] = "1"
    os.environ["LENS_FORCE_SAMPLE"] = "0"
    os.environ["SOURCE_DATABASE_URL"] = SOURCE
    os.environ["ONTOLOGY_STORE_URL"] = STORE
    os.environ.pop("ANTHROPIC_API_KEY", None)
    os.environ.pop("GEMINI_API_KEY", None)
    try:
        from model_bridge import STATS
        from source_db import load_synthetic_postgres

        _reset_databases()
        load_synthetic_postgres(SOURCE)
        before_forwarded = STATS.forwarded
        from build_job import run_blocking

        run_blocking(omit_sample_values=False)
        from pgurl import apply_store_env

        apply_store_env(STORE)
        from auto_ontology.dal.terms import fetch_all_terms, semantic_layer_calculated

        assert semantic_layer_calculated()
        names = {row["name"] for row in fetch_all_terms()}
        assert "Customer Master" in names
        assert "Order Header" in names
        from build_job import compilation_counts

        tables, terms, embedded = compilation_counts()
        assert tables == 5
        assert terms >= 5
        assert embedded > 0
        import psycopg

        with psycopg.connect(STORE) as connection:
            assert connection.execute("SELECT to_regclass('frontend.configurations')").fetchone()[0]
        assert STATS.embed > 0
        assert STATS.chat > 0
        assert STATS.forwarded == before_forwarded
        seen = STATS.embed_inputs + STATS.chat_inputs
        assert any("Ada" in text for text in seen)
    finally:
        _restore()


def test_skip_samples_keeps_row_values_off_the_mock():
    os.environ["LENS_MOCK_MODELS"] = "1"
    os.environ["LENS_FORCE_SAMPLE"] = "0"
    os.environ["SOURCE_DATABASE_URL"] = SOURCE
    os.environ["ONTOLOGY_STORE_URL"] = STORE
    os.environ.pop("ANTHROPIC_API_KEY", None)
    os.environ.pop("GEMINI_API_KEY", None)
    try:
        from model_bridge import STATS
        from source_db import load_synthetic_postgres

        _reset_databases()
        load_synthetic_postgres(SOURCE)
        STATS.embed_inputs.clear()
        STATS.chat_inputs.clear()
        from build_job import run_blocking

        run_blocking(omit_sample_values=True)
        seen = "\n".join(STATS.embed_inputs + STATS.chat_inputs)
        assert "Ada" not in seen
        assert "Fay" not in seen
        from pgurl import apply_store_env

        apply_store_env(STORE)
        from auto_ontology.dal.terms import semantic_layer_calculated

        assert semantic_layer_calculated()
    finally:
        _restore()


def test_empty_and_all_null_tables_are_listed_and_the_build_finishes():
    os.environ["LENS_MOCK_MODELS"] = "1"
    os.environ["LENS_FORCE_SAMPLE"] = "0"
    os.environ["SOURCE_DATABASE_URL"] = "postgresql://postgres@127.0.0.1:5432/lens_edge_source"
    os.environ["ONTOLOGY_STORE_URL"] = "postgresql://postgres@127.0.0.1:5432/lens_edge_store"
    os.environ.pop("ANTHROPIC_API_KEY", None)
    os.environ.pop("GEMINI_API_KEY", None)
    try:
        import psycopg

        admin = psycopg.connect("postgresql://postgres@127.0.0.1:5432/postgres", autocommit=True)
        admin.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname IN ('lens_edge_source', 'lens_edge_store') AND pid <> pg_backend_pid()"
        )
        admin.execute("DROP DATABASE IF EXISTS lens_edge_source")
        admin.execute("DROP DATABASE IF EXISTS lens_edge_store")
        admin.execute("CREATE DATABASE lens_edge_source")
        admin.execute("CREATE DATABASE lens_edge_store")
        admin.close()
        with psycopg.connect(os.environ["SOURCE_DATABASE_URL"], autocommit=True) as source:
            source.execute(
                """
                CREATE TABLE normal_cust (id int primary key, name text);
                INSERT INTO normal_cust VALUES (1, 'Ada'), (2, 'Bea');
                CREATE TABLE empty_docs (id int primary key, title text, body text);
                CREATE TABLE all_null_notes (id int, note text, extra text);
                INSERT INTO all_null_notes VALUES (NULL, NULL, NULL);
                CREATE TABLE one_status (id int primary key, status text);
                INSERT INTO one_status VALUES (1, 'open'), (2, 'open');
                CREATE TABLE only_null_col (note text);
                INSERT INTO only_null_col VALUES (NULL);
                """
            )
        from build_job import run_blocking, status
        from table_guards import skipped_tables

        run_blocking(omit_sample_values=False)
        reasons = {row["table"]: row["reason"] for row in skipped_tables()}
        assert reasons["public.empty_docs"] == "empty table"
        assert reasons["public.all_null_notes"] == "all-null columns"
        assert reasons["public.only_null_col"] == "all-null columns"
        assert "public.one_status" not in reasons
        assert "public.normal_cust" not in reasons
        current = status()
        assert current["state"] == "done"
        assert current["error"] is None
        assert any(row["reason"] == "empty table" for row in current["skipped"])
        from pgurl import apply_store_env

        apply_store_env(os.environ["ONTOLOGY_STORE_URL"])
        from auto_ontology.dal.terms import fetch_all_terms

        assert len(fetch_all_terms()) >= 5
    finally:
        _restore()


def test_postgres_numeric_date_and_uuid_rows_are_json():
    import json
    from datetime import date
    from uuid import UUID

    import psycopg
    from starlette.responses import JSONResponse

    from grade import execute_on

    url = "postgresql://postgres@127.0.0.1:5432/lens_types"
    admin = psycopg.connect("postgresql://postgres@127.0.0.1:5432/postgres", autocommit=True)
    admin.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        "WHERE datname = 'lens_types' AND pid <> pg_backend_pid()"
    )
    admin.execute("DROP DATABASE IF EXISTS lens_types")
    admin.execute("CREATE DATABASE lens_types")
    admin.close()
    person = UUID("12345678-1234-5678-1234-567812345678")
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            """
            CREATE TABLE pay (
              amount numeric,
              hired date,
              person uuid,
              blob bytea,
              ratio float8
            )
            """
        )
        connection.execute(
            "INSERT INTO pay VALUES (%s, %s, %s, %s, %s)",
            (100.50, date(2026, 12, 1), person, b"\xff", float("nan")),
        )
    result = execute_on(url, "SELECT amount, hired, person, blob, ratio FROM pay", "postgres")
    assert result["error"] is None
    rendered = json.loads(JSONResponse({"rows": result["rows"]}).body)
    assert rendered["rows"] == [[100.5, "2026-12-01", str(person), "<1 bytes>", None]]


def _restore() -> None:
    os.environ["LENS_FORCE_SAMPLE"] = "1"
    os.environ.pop("SOURCE_DATABASE_URL", None)
    os.environ.pop("ONTOLOGY_STORE_URL", None)
    os.environ.pop("POSTGRES_USER", None)
    os.environ.pop("POSTGRES_PASSWORD", None)
    os.environ.pop("POSTGRES_HOST", None)
    os.environ.pop("POSTGRES_PORT", None)
    os.environ.pop("POSTGRES_DATABASE", None)
    os.environ.pop("CONNECTION_STRINGS", None)
    os.environ["LENS_MOCK_MODELS"] = "0"
