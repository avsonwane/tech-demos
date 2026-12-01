"""Apply the vendored Auto Ontology Alembic migrations to a fresh store.

The installed wheel does not ship ``alembic/``. These files are the v1.3.0
tree from https://github.com/NVIDIA/auto-ontology (Apache-2.0), copied under
``vendor/alembic`` with their copyright headers intact. ``env.py`` still
reads ``POSTGRES_*``; this script sets those from ``ONTOLOGY_STORE_URL`` and
does not print the URL.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from pgurl import apply_store_env, same_database

VENDOR = Path(__file__).parent / "vendor" / "alembic"


def migrate(url: str) -> None:
    apply_store_env(url)
    import psycopg

    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
        connection.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    from alembic import command
    from alembic.config import Config

    config = Config()
    config.set_main_option("script_location", str(VENDOR))
    # env.py replaces this from POSTGRES_* before connecting.
    config.set_main_option("sqlalchemy.url", "postgresql://localhost/placeholder")
    command.upgrade(config, "head")

    import sys as _sys

    session = _sys.modules.get("auto_ontology.dal.session")
    if session is not None:
        session.dispose_engine()
    _ensure_frontend_configurations(url)


def _ensure_frontend_configurations(url: str) -> None:
    """Create the empty settings table the library reads feature flags from.

    Without it every flag read logs a traceback and falls back. An empty
    table is the same fallback, without the traceback. Distinct-value probing
    stays on, which is the library default when the row is absent.
    """
    import psycopg

    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute("CREATE SCHEMA IF NOT EXISTS frontend")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS frontend.configurations (
                key text PRIMARY KEY,
                value text NOT NULL,
                updated_at timestamptz NOT NULL DEFAULT now()
            )
            """
        )


def _dispose_engine() -> None:
    session = sys.modules.get("auto_ontology.dal.session")
    if session is not None:
        session.dispose_engine()


def reset_store(url: str) -> None:
    """Drop the ontology store and migrate it again.

    Refuses when *url* is the same database as ``SOURCE_DATABASE_URL``.
    The source database is never opened for a write here.
    """
    from source_db import source_database_url

    source = source_database_url()
    if source and same_database(source, url):
        raise RuntimeError(
            "Refusing to reset ONTOLOGY_STORE_URL because it is the same database as SOURCE_DATABASE_URL."
        )
    apply_store_env(url)
    _dispose_engine()
    import psycopg

    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = current_database() AND pid <> pg_backend_pid()"
        )
        connection.execute("DROP SCHEMA IF EXISTS vdb CASCADE")
        connection.execute("DROP SCHEMA IF EXISTS frontend CASCADE")
        connection.execute("DROP SCHEMA IF EXISTS public CASCADE")
        connection.execute("CREATE SCHEMA public")
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
        connection.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    migrate(url)


def main() -> int:
    from envfile import load_env_file

    load_env_file(Path(__file__).resolve().parent.parent / ".env")
    url = os.environ.get("ONTOLOGY_STORE_URL", "").strip()
    if not url:
        print("ONTOLOGY_STORE_URL is not set.", file=sys.stderr)
        return 2
    if "--reset" in sys.argv:
        reset_store(url)
        print("Ontology store was reset and migrated to Alembic head.")
        return 0
    migrate(url)
    print("Ontology store schema is at Alembic head.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
