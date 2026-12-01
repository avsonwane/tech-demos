import pytest

from migrate_store import reset_store
from pgurl import parse_pg_url, same_database, with_read_only


def test_read_only_option_is_added_once():
    url = with_read_only("postgresql://reader:secret@db.example:5432/hrms?sslmode=require")
    assert "sslmode=require" in url
    assert "%20" in url
    assert "+" not in url
    assert url.count("default_transaction_read_only") == 1
    assert with_read_only(url).count("default_transaction_read_only") == 1


def test_parse_splits_the_store_url():
    parsed = parse_pg_url("postgresql://ontology:change-me@localhost:5433/auto_ontology")
    assert parsed == {
        "user": "ontology",
        "password": "change-me",
        "host": "localhost",
        "port": "5433",
        "database": "auto_ontology",
    }


def test_same_database_ignores_user_and_password():
    source = "postgresql://reader:secret-source@localhost:5432/hrms"
    assert same_database(source, "postgresql://ontology:other@127.0.0.1:5432/hrms")
    assert not same_database(source, "postgresql://ontology:other@localhost:5432/auto_ontology")
    assert not same_database(source, "postgresql://ontology:other@db.internal:5432/hrms")


def test_reset_refuses_the_source_database(monkeypatch):
    monkeypatch.setenv("SOURCE_DATABASE_URL", "postgresql://reader:secret-source@localhost:5432/hrms")
    with pytest.raises(RuntimeError, match="same database") as caught:
        reset_store("postgresql://ontology:secret-store@localhost:5432/hrms")
    assert "secret-source" not in str(caught.value)
    assert "secret-store" not in str(caught.value)
