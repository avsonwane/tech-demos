import json
import os
from pathlib import Path

os.environ["LENS_FORCE_SAMPLE"] = "1"
os.environ.pop("ANTHROPIC_API_KEY", None)

import httpx
import pytest
from openai import OpenAI
from openai.types.create_embedding_response import CreateEmbeddingResponse

from auto_ontology.utils import embedding
from auto_ontology.utils.embedding import EmbedParams, embed_texts
from build_job import describe_compilation
from model_bridge import (
    chat_completion,
    embedding_body,
    fill_tool_arguments,
    repair_gemini_embedding_payload,
)
from sample_policy import apply_compile_policy, restore_compile_policy

# Gemini's OpenAI-compatible embeddings endpoint omits ``index`` when the value
# is 0 (proto3 does not serialize the default). The second item keeps ``index: 1``.
# The vectors are shortened from a real response; the live bridge still requires 2048.
RECORDED = json.loads(
    (Path(__file__).parent / "fixtures" / "gemini_embedding_response.json").read_text()
)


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


def test_recorded_gemini_body_omits_index_zero_and_repair_satisfies_embed_texts(monkeypatch):
    single = {**RECORDED, "data": [RECORDED["data"][0]]}
    parsed = CreateEmbeddingResponse.construct(**single)
    assert parsed.data[0].index is None

    def _install(body: dict):
        def _client(params: EmbedParams) -> OpenAI:
            def _record(request: httpx.Request) -> httpx.Response:
                return httpx.Response(200, json=body)

            return embedding._new_client(params, httpx.Client(transport=httpx.MockTransport(_record)))

        monkeypatch.setattr(embedding, "_client", _client)

    _install(single)
    with pytest.raises(RuntimeError, match=r"1 vector\(s\) for 1 input"):
        embed_texts(["customers"], EmbedParams("gemini-embedding-001", "https://embed.example/v1", "local"), "query")

    repaired = repair_gemini_embedding_payload(RECORDED, expected_dimensions=3)
    assert [item["index"] for item in repaired["data"]] == [0, 1]
    assert repaired["data"][0]["embedding"] == pytest.approx([0.6, 0.8, 0.0])
    _install(repaired)
    vectors = embed_texts(
        ["customers", "orders"],
        EmbedParams("gemini-embedding-001", "https://embed.example/v1", "local"),
        "passage",
    )
    assert vectors[0] == pytest.approx([0.6, 0.8, 0.0])
    assert vectors[1] == pytest.approx([0.0, 0.6, 0.8])


def test_a_gemini_vector_of_the_wrong_length_is_rejected():
    with pytest.raises(ValueError, match="3-d vector") as caught:
        repair_gemini_embedding_payload(RECORDED, expected_dimensions=2048)
    assert "2048-d" in str(caught.value)


def test_a_short_compile_is_reported_instead_of_finished():
    message = describe_compilation(
        525,
        5,
        0,
        ["Embedding endpoint returned 1 vector(s) for 1 input(s)."],
    )
    assert message is not None
    assert "5 terms" in message
    assert "525 catalog tables" in message
    assert "0 embedding" in message
    assert "Reset the ontology store" in message
    assert describe_compilation(5, 5, 12, []) is None
    assert describe_compilation(525, 500, 4000, [], skipped=20) is None
    assert describe_compilation(525, 5, 0, [], skipped=20) is not None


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
