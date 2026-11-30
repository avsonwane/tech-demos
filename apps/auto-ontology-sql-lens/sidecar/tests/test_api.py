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


def test_health_does_not_echo_a_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-DO-NOT-LEAK")
    monkeypatch.setenv("LENS_FORCE_SAMPLE", "1")
    body = client.get("/api/health").json()
    dumped = str(body)
    assert "DO-NOT-LEAK" not in dumped
    assert body["mode"] == "sample"
