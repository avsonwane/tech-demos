import os

os.environ["LENS_FORCE_SAMPLE"] = "1"
os.environ.pop("ANTHROPIC_API_KEY", None)

from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_health_is_sample_mode_and_names_the_library():
    body = client.get("/api/health").json()
    assert body["mode"] == "sample"
    assert body["library"].startswith("auto-ontology-server 1.3.0")
    assert body["as_of"] == "2026-11-30"
    assert "no model was called" in body["detail"]
    assert "sk-" not in body["detail"]


def test_schema_lists_the_cryptic_tables():
    body = client.get("/api/schema").json()
    assert body["tables"] == ["cust_mstr", "geo_dim", "t_ord_hdr", "t_ord_ln", "wh_reg"]
    assert "amt_x" in body["ddl"]
    assert "ship_reg" in body["ddl"]


def test_ontology_joins_come_from_the_connector():
    body = client.get("/api/ontology").json()
    assert body["source"] == "recorded"
    assert body["joins_from"].endswith("SQLiteDatabase.get_fks")
    edges = {(j["from_table"], j["from_column"], j["to_table"]) for j in body["joins"]}
    assert ("t_ord_hdr", "ship_reg", "wh_reg") in edges
    warehouse = next(j for j in body["joins"] if j["from_column"] == "ship_reg")
    assert "Not valid for revenue by region" in warehouse["note"]
    names = {term["name"] for term in body["terms"]}
    assert {"Customer", "Customer Region", "Warehouse Region", "Order"} <= names
    assert any(metric["name"] == "Revenue" for metric in body["metrics"])
    assert any(item["term"] == "Customer" and "buyer" in item["aliases"] for item in body["synonyms"])


def test_preset_is_marked_on_both_lanes():
    response = client.post("/api/ask", json={"preset_id": "revenue-by-region"})
    body = response.json()
    assert body["mode"] == "sample"
    assert body["raw"]["marker"] == "incorrect"
    assert body["ontology"]["marker"] == "correct"
    assert "SUM" in body["raw"]["sql"].upper()
    assert body["raw"]["steps"]
    assert body["ontology"]["steps"]
    assert body["ontology"]["rows"]


def test_repeat_and_churn_presets():
    repeat = client.post("/api/ask", json={"preset_id": "repeat-customers"}).json()
    churn = client.post("/api/ask", json={"preset_id": "churned-customers"}).json()
    assert repeat["raw"]["marker"] == "incorrect"
    assert repeat["ontology"]["marker"] == "correct"
    assert churn["raw"]["marker"] == "incorrect"
    assert churn["ontology"]["marker"] == "correct"
    assert [row[0] for row in churn["ontology"]["rows"]] == ["Cy South", "Dee Mid"]


def test_free_text_in_sample_mode_is_not_a_fake_answer():
    body = client.post("/api/ask", json={"question": "How many tables are there?"}).json()
    assert body["mode"] == "sample"
    assert body["raw"]["marker"] == "ungraded"
    assert body["ontology"]["marker"] == "ungraded"
    assert body["raw"]["sql"] == ""
    assert "presets" in body["raw"]["note"]


def test_one_lane_can_fail_while_decimal_rows_still_render(monkeypatch):
    from datetime import date
    from decimal import Decimal
    from uuid import UUID

    monkeypatch.setattr("app.sample_mode", lambda: False)
    monkeypatch.setattr("app.schema_view", lambda: {"engine": "postgres", "ddl": "create table pay (amount numeric);"})
    monkeypatch.setattr("app.read_only_source_url", lambda: "postgresql://postgres@127.0.0.1:5432/unused")

    def raw_blows(*_args, **_kwargs):
        raise RuntimeError("raw lane exploded")

    person = UUID("12345678-1234-5678-1234-567812345678")

    def ontology_rows(*_args, **_kwargs):
        return {
            "sql": "select amount, hired, person from pay",
            "steps": ["read the term"],
            "columns": ["amount", "hired", "person"],
            "rows": [[Decimal("100.50"), Decimal("100.00"), date(2026, 12, 1), person]],
            "error": None,
            "correct": None,
            "marker": "ungraded",
            "note": "fixture",
        }

    monkeypatch.setattr("app.live_raw", raw_blows)
    monkeypatch.setattr("app.live_ontology", ontology_rows)
    response = client.post("/api/ask", json={"question": "what's the salary for this month?"})
    assert response.status_code == 200
    body = response.json()
    assert "raw lane exploded" in body["raw"]["error"]
    assert body["ontology"]["rows"] == [[100.5, 100, "2026-12-01", str(person)]]
    assert body["ontology"]["error"] is None


def test_sample_ask_stays_on_anthropic(monkeypatch):
    monkeypatch.delenv("CHAT_PROVIDER", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    body = client.post("/api/ask", json={"preset_id": "revenue-by-region"}).json()
    assert body["compare"] is False
    assert body["provider"] == "anthropic"
    assert body["model"] == "claude-sonnet-4-5"
    assert "providers" not in body
    assert body["raw"]["marker"] == "incorrect"
    assert body["ontology"]["marker"] == "correct"


def test_compare_keeps_claude_when_gemini_errors(monkeypatch):
    monkeypatch.setattr("app.sample_mode", lambda: False)
    monkeypatch.setattr("app.schema_view", lambda: {"engine": "postgres", "ddl": "create table pay (amount numeric);"})
    monkeypatch.setattr("app.read_only_source_url", lambda: "postgresql://postgres@127.0.0.1:5432/unused")
    monkeypatch.setenv("CHAT_PROVIDER", "anthropic")

    def raw(*_args, provider="anthropic", **_kwargs):
        if provider == "gemini":
            raise RuntimeError("gemini chat failed")
        return {
            "sql": "select 1",
            "steps": ["claude"],
            "columns": ["n"],
            "rows": [[1]],
            "error": None,
            "correct": None,
            "marker": "ungraded",
            "note": "claude raw",
            "provider": "anthropic",
            "model": "claude-sonnet-4-5",
            "input_tokens": 9,
            "output_tokens": 4,
        }

    def ontology(*_args, provider="anthropic", **_kwargs):
        if provider == "gemini":
            raise RuntimeError("gemini ontology failed")
        return {
            "sql": "select 2",
            "steps": ["claude ontology"],
            "columns": ["n"],
            "rows": [[2]],
            "error": None,
            "correct": None,
            "marker": "ungraded",
            "note": "claude ontology",
            "provider": "anthropic",
            "model": "claude-sonnet-4-5",
            "input_tokens": None,
            "output_tokens": None,
        }

    monkeypatch.setattr("app.live_raw", raw)
    monkeypatch.setattr("app.live_ontology", ontology)
    response = client.post(
        "/api/ask",
        json={"question": "what's the salary for this month?", "compare": True},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["compare"] is True
    assert body["provider"] == "anthropic"
    assert body["providers"]["anthropic"]["raw"]["sql"] == "select 1"
    assert body["providers"]["anthropic"]["raw"]["input_tokens"] == 9
    assert body["providers"]["anthropic"]["ontology"]["rows"] == [[2]]
    assert "gemini chat failed" in body["providers"]["gemini"]["raw"]["error"]
    assert "gemini ontology failed" in body["providers"]["gemini"]["ontology"]["error"]
    assert body["raw"]["sql"] == "select 1"


def test_health_does_not_echo_a_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-DO-NOT-LEAK")
    monkeypatch.setenv("LENS_FORCE_SAMPLE", "1")
    body = client.get("/api/health").json()
    dumped = str(body)
    assert "DO-NOT-LEAK" not in dumped
    assert body["mode"] == "sample"
