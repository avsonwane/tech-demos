"""Postgres URLs for the source database and the ontology store.

The source URL the app actually opens always sets
``default_transaction_read_only``. That is a server setting, so a statement
cannot turn it off mid-transaction.
"""

from __future__ import annotations

import os
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit, urlunsplit


def parse_pg_url(url: str) -> dict[str, str]:
    parts = urlsplit(url)
    database = unquote(parts.path.lstrip("/").split("?", 1)[0])
    return {
        "user": unquote(parts.username or ""),
        "password": unquote(parts.password or ""),
        "host": parts.hostname or "localhost",
        "port": str(parts.port or 5432),
        "database": database,
    }


def _host_key(host: str) -> str:
    folded = host.casefold()
    if folded in {"localhost", "127.0.0.1", "::1"}:
        return "localhost"
    return folded


def same_database(left: str, right: str) -> bool:
    """True when both URLs name the same host, port, and database."""
    a = parse_pg_url(left)
    b = parse_pg_url(right)
    return bool(a["database"]) and (
        _host_key(a["host"]) == _host_key(b["host"])
        and a["port"] == b["port"]
        and a["database"].casefold() == b["database"].casefold()
    )


def apply_store_env(url: str) -> None:
    """Point Auto Ontology's ``POSTGRES_*`` settings at the ontology store."""
    parsed = parse_pg_url(url)
    os.environ["POSTGRES_USER"] = parsed["user"]
    os.environ["POSTGRES_PASSWORD"] = parsed["password"]
    os.environ["POSTGRES_HOST"] = parsed["host"]
    os.environ["POSTGRES_PORT"] = parsed["port"]
    os.environ["POSTGRES_DATABASE"] = parsed["database"]


def store_connection_string() -> str:
    """The store URL Auto Ontology's helper would build from ``POSTGRES_*``."""
    user = quote(os.environ.get("POSTGRES_USER", ""), safe="")
    password = quote(os.environ.get("POSTGRES_PASSWORD", ""), safe="")
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5432")
    database = quote(os.environ.get("POSTGRES_DATABASE", ""), safe="")
    return f"postgresql://{user}:{password}@{host}:{port}/{database}"


def with_read_only(url: str) -> str:
    """Return *url* with ``default_transaction_read_only=on`` in libpq options."""
    parts = urlsplit(url)
    kept: list[tuple[str, str]] = []
    options: list[str] = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        if key == "options":
            options.append(value)
        else:
            kept.append((key, value))
    flag = "-c default_transaction_read_only=on"
    if not any(flag in item for item in options):
        options.append(flag)
    kept.append(("options", " ".join(options)))
    # quote, not the default quote_plus: libpq keeps a '+' in `options` as part
    # of the parameter name (`+default_transaction_read_only`).
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(kept, quote_via=quote), parts.fragment)
    )
