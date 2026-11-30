import os

os.environ["LENS_FORCE_SAMPLE"] = "1"
os.environ.pop("ANTHROPIC_API_KEY", None)

from shop import GLOSSARY_LEAKS, build_database, schema_ddl
from ontology import library_joins


def _edges(path):
    return {
        (edge["from_table"], edge["from_column"], edge["to_table"], edge["to_column"])
        for edge in library_joins(path)
    }


def test_connector_sees_the_warehouse_join_and_the_customer_region(tmp_path):
    path = build_database(tmp_path / "shop.sqlite")
    edges = _edges(path)
    assert ("t_ord_hdr", "ship_reg", "wh_reg", "reg_cd") in edges
    assert ("cust_mstr", "reg_cd", "geo_dim", "reg_cd") in edges
    assert ("t_ord_hdr", "cid", "cust_mstr", "cid") in edges
    assert ("t_ord_ln", "oid", "t_ord_hdr", "oid") in edges
    assert len(edges) == 4


def test_ddl_does_not_spell_out_the_business_terms(tmp_path):
    path = build_database(tmp_path / "shop.sqlite")
    ddl = schema_ddl(path).lower()
    for word in GLOSSARY_LEAKS:
        assert word not in ddl


def test_public_agent_surfaces_are_the_installed_library():
    from auto_ontology.catalog.ingest import ingest_catalog
    from auto_ontology.retrieval.text_to_sql.main import stream_agent_response
    from auto_ontology.semantic.compile import run_semantic_compilation

    assert callable(ingest_catalog)
    assert callable(run_semantic_compilation)
    assert callable(stream_agent_response)
