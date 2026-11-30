"""Compile the sample database with Auto Ontology's own pipeline.

Requires Postgres + pgvector, the upstream Alembic migrations (they are not
in the installed wheel), ``CONNECTION_STRINGS`` pointing at the SQLite file,
and embedding plus chat endpoints. Anthropic has no embeddings API; set
``EMBED_*`` to an OpenAI-compatible embedding server.

This script does not run from ``bun run dev``. Sample mode does not need it.
"""

from __future__ import annotations

import os
import sys


def main() -> int:
    missing = [name for name in ("POSTGRES_USER", "POSTGRES_PASSWORD", "CONNECTION_STRINGS") if not os.environ.get(name)]
    if missing:
        print(
            "Refusing to compile. Set "
            + ", ".join(missing)
            + ". The semantic graph lives in Postgres, and the Alembic migrations ship in the Auto Ontology repo, not the wheel.",
            file=sys.stderr,
        )
        return 2
    from auto_ontology.catalog.ingest import ingest_catalog
    from auto_ontology.connectors.registry import create_connector
    from auto_ontology.semantic.compile import run_semantic_compilation

    connector = create_connector(os.environ["CONNECTION_STRINGS"].split(",")[0].strip())
    print(f"Ingesting {connector.database_name} via auto_ontology.catalog.ingest")
    ingest_catalog(connector)
    print("Compiling via auto_ontology.semantic.compile.run_semantic_compilation")
    count = run_semantic_compilation(connector.database_name)
    print(f"Compiled {count} table visit(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
