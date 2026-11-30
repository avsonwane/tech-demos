from pgurl import parse_pg_url, with_read_only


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
