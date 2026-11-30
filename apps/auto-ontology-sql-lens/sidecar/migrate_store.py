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

from pgurl import apply_store_env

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


def main() -> int:
    url = os.environ.get("ONTOLOGY_STORE_URL", "").strip()
    if not url:
        print("ONTOLOGY_STORE_URL is not set.", file=sys.stderr)
        return 2
    migrate(url)
    print("Ontology store schema is at Alembic head.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
