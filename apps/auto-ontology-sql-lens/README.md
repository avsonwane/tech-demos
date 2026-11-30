# Auto Ontology SQL Lens

A single-user demo of [NVIDIA Auto Ontology](https://github.com/NVIDIA/auto-ontology) 1.3.0 (Apache-2.0). The library reads database metadata and builds a semantic graph — business terms mapped to tables and columns, valid joins, metrics as reusable SQL, synonyms, and lineage — that an agent consults before it writes SQL. Every answer is supposed to come back with the SQL and the steps that produced it.

This page asks one question of a small SQLite shop whose names are cryptic (`t_ord_hdr`, `cust_mstr`, `amt_x`, `flg_st`) and whose warehouse join (`t_ord_hdr.ship_reg` → `wh_reg`) is the wrong path for “revenue by region.” The question is answered two ways:

1. **Raw schema.** The model sees only the DDL.
2. **Auto Ontology.** The model is grounded in the semantic graph.

Each lane shows the SQL, the step trail, the rows from running that SQL on the sample database, and a correct or incorrect mark against a known answer for the presets.

## Sources

- Repository: [NVIDIA/auto-ontology](https://github.com/NVIDIA/auto-ontology) at tag `v1.3.0` (`25318762ed36b717b4d87a6826e09ea42fccef3f`)
- Docs: [nvidia.github.io/auto-ontology](https://nvidia.github.io/auto-ontology/)
- MCP tools: [docs/mcp.md](https://github.com/NVIDIA/auto-ontology/blob/main/docs/mcp.md)
- Bookmark: [https://x.com/techNmak/status/2126340380950229228](https://x.com/techNmak/status/2126340380950229228)

The sidecar installs the real `auto-ontology-server` package. Joins come from `SQLiteDatabase.get_fks` via `create_connector`. Query execution uses that connector’s `execute`. A compiled graph, when Postgres reports one, is read with `fetch_all_terms` and `list_sql_attributes`. A live grounded answer calls `stream_agent_response`, the same agent behind the MCP `ask_question` tool. `compile_graph.py` calls `ingest_catalog` and `run_semantic_compilation`.

## Run

Requires [Bun](https://bun.sh), [uv](https://docs.astral.sh/uv/), Python 3.12, and a C compiler. The first install builds `twofish` (pulled in by `pyjks`), which needs Python headers (`python3-dev` on Debian/Ubuntu).

```bash
cd apps/auto-ontology-sql-lens
bun install
bun run dev
```

Open http://127.0.0.1:5177/

- Vite: port **5177**
- API: port **8013**
- Optional bridge that strips an `openai/` model prefix and forwards chat completions to Anthropic, started only for a live ontology answer: port **8014**

`bun run dev` creates `sidecar/.venv` on first run and installs Auto Ontology 1.3.0 from Git.

## Sample mode and live mode

If `ANTHROPIC_API_KEY` is unset, the page runs in **sample mode**. The three presets play a recorded comparison. The SQL is still executed on the sample database and graded. Joins are still read through the SQLite connector. Terms, metrics, and synonyms are a recorded semantic layer, labeled on the page, because compiling the graph needs Postgres with pgvector, the upstream Alembic migrations (they are not in the wheel), and an embedding model. Anthropic does not host embeddings.

Set `ANTHROPIC_API_KEY` to call Claude for the raw lane. The default model is `claude-sonnet-4-5` (`ANTHROPIC_MODEL` overrides it). The key is never printed, logged, or written to a file. The ontology lane calls Auto Ontology’s agent only when that compiled store is reachable. `LENS_FORCE_SAMPLE=1` keeps the recorded run even if a key is present.

To compile for real, point `POSTGRES_*` at a migrated Auto Ontology database, set `CONNECTION_STRINGS` to the SQLite URL, set `EMBED_*` to an OpenAI-compatible embedding endpoint, then:

```bash
cd sidecar
.venv/bin/python compile_graph.py
```

## Tests

```bash
bun test
bun run test:py
```

Neither suite calls a model.
