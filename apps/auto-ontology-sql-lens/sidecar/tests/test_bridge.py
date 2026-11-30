import os

os.environ["LENS_FORCE_SAMPLE"] = "1"
os.environ.pop("ANTHROPIC_API_KEY", None)

from model_bridge import chat_completion, embedding_body, fill_tool_arguments
from sample_policy import apply_compile_policy, restore_compile_policy


def test_term_tool_uses_the_table_and_columns_from_the_prompt():
    arguments = fill_tool_arguments(
        {
            "type": "object",
            "required": ["terms"],
            "properties": {"terms": {"type": "array"}},
        },
        "Table: cust_mstr\nsource_column=nm (text)\nsource_column=flg_act (integer)\n",
    )
    term = arguments["terms"][0]
    assert term["name"] == "Customer Master"
    assert [item["source_column"] for item in term["attributes"]] == ["nm", "flg_act"]


def test_mock_embedding_matches_the_store_dimension():
    body = embedding_body({"input": ["alpha", "beta"]})
    assert len(body["data"]) == 2
    assert len(body["data"][0]["embedding"]) == 2048
    assert body["data"][0]["embedding"] != body["data"][1]["embedding"]


def test_mock_chat_returns_a_tool_call_when_tools_are_offered():
    body = chat_completion(
        {
            "messages": [{"role": "user", "content": "Table: geo_dim\nsource_column=reg_cd\n"}],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "RawTableTermsResult",
                        "parameters": {
                            "type": "object",
                            "required": ["terms"],
                            "properties": {"terms": {"type": "array"}},
                        },
                    },
                }
            ],
        }
    )
    call = body["choices"][0]["message"]["tool_calls"][0]
    assert call["function"]["name"] == "RawTableTermsResult"
    assert "Geo Dim" in call["function"]["arguments"]


def test_skip_samples_uses_auto_ontology_knobs():
    import auto_ontology.semantic.visit_enter as visit_enter

    original = visit_enter._PROFILING_SAMPLE_LIMIT
    apply_compile_policy(True)
    try:
        assert visit_enter._PROFILING_SAMPLE_LIMIT == 0
        assert os.environ["PREVENT_SEMANTIC_FK_DB_QUERIES"] == "true"
    finally:
        restore_compile_policy()
        apply_compile_policy(False)
        assert visit_enter._PROFILING_SAMPLE_LIMIT == original
