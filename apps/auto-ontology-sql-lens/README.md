# Auto Ontology SQL Lens

A single-user demo of [NVIDIA Auto Ontology](https://github.com/NVIDIA/auto-ontology) 1.3.0 (Apache-2.0). The library reads database metadata and builds a semantic graph — business terms mapped to tables and columns, valid joins, metrics as reusable SQL, synonyms, and lineage — that an agent consults before it writes SQL. Every answer is supposed to come back with the SQL and the steps that produced it.

This page asks one question of a small SQLite shop whose names are cryptic (`t_ord_hdr`, `cust_mstr`, `amt_x`, `flg_st`) and whose warehouse join (`t_ord_hdr.ship_reg` → `wh_reg`) is the wrong path for “revenue by region.” The question is answered two ways:

1. **Raw schema.** The model sees only the DDL.
2. **Auto Ontology.** The model is grounded in the semantic graph.

Each lane shows the SQL, the step trail, and the rows from running that SQL. The bundled sample marks presets correct or incorrect. A Postgres database you point at has no known answer, so those lanes are not marked.

## Sources

- Repository: [NVIDIA/auto-ontology](https://github.com/NVIDIA/auto-ontology) at tag `v1.3.0` (`25318762ed36b717b4d87a6826e09ea42fccef3f`)
- Docs: [nvidia.github.io/auto-ontology](https://nvidia.github.io/auto-ontology/)
- MCP tools: [docs/mcp.md](https://github.com/NVIDIA/auto-ontology/blob/main/docs/mcp.md)
- Bookmark: [https://x.com/techNmak/status/2126340380950229228](https://x.com/techNmak/status/2126340380950229228)

The sidecar installs the real `auto-ontology-server` package. Joins come from `SQLiteDatabase.get_fks` via `create_connector`. Query execution uses that connector’s `execute`. A compiled graph, when Postgres reports one, is read with `fetch_all_terms` and `list_sql_attributes`. A live grounded answer calls `stream_agent_response`, the same agent behind the MCP `ask_question` tool. `compile_graph.py` calls `ingest_catalog` and `run_semantic_compilation`.

## Run

Requires [Bun](https://bun.sh), [uv](https://docs.astral.sh/uv/), Python 3.12, and a C compiler. The first install builds `twofish` (pulled in by `pyjks`), which needs Python headers (`python3-dev` on Debian/Ubuntu).

With nothing configured, the bundled SQLite shop is enough:

```bash
cd apps/auto-ontology-sql-lens
bun install
bun run dev
```

Open http://127.0.0.1:5177/

### Live mode, one command after `.env`

```bash
cp .env.example .env
# fill in SOURCE_DATABASE_URL, ONTOLOGY_STORE_URL, ANTHROPIC_API_KEY, GEMINI_API_KEY
docker compose up -d   # only if you want the bundled pgvector store on port 5433
bun install && bun run dev
```

`bun run dev` loads `.env` without printing it, migrates the ontology store, and serves the page. Click **Build ontology**. The source connection is opened with `default_transaction_read_only=on`.

- Vite: port **5177**
- API: port **8013**
- Local model bridge: port **8014**. Chat goes to Anthropic (`claude-sonnet-4-5`, override with `ANTHROPIC_MODEL`) unless `CHAT_PROVIDER=gemini`. Embeddings go to Gemini (`gemini-embedding-001`) at `https://generativelanguage.googleapis.com/v1beta/openai/embeddings` either way. The library does not send `dimensions` and does send NVIDIA-only fields, so the bridge asks for 2048 (the store column; Gemini accepts 128–3072) and drops those fields. `gemini-embedding-001` leaves a truncated vector unnormalized, so the bridge normalizes it. Gemini also omits `index` when it is 0; the bridge fills that in, because Auto Ontology rejects the gap. Rerank stays on this machine.

### Gemini chat and compare

`CHAT_PROVIDER` is `anthropic` or `gemini`. Unset means Anthropic, so a current `.env` keeps calling Claude. `gemini` sends chat to `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions` with the existing `GEMINI_API_KEY`. `GEMINI_CHAT_MODEL` defaults to `gemini-3.1-pro-preview`, the current Pro-tier model (`gemini-3-pro-preview` was shut down on 9 Mar 2026). Set `GEMINI_CHAT_MODEL=gemini-3.8-flash` for the cheaper stable Flash-tier model. Embeddings stay on `gemini-embedding-001`. Switching the chat model does not change the vector column, so the ontology store does not need a reset.

**Build ontology** uses whichever chat provider is selected. **Compare Claude and Gemini** on the page runs one question through both providers at once, on the raw-schema lane and the Auto Ontology lane. Each cell shows the SQL, the rows or the error, the latency, and token counts when the API returns them. A failure on one provider stays on that side. There is no dollar-cost estimate. In sample mode the checkbox still lays the columns out, and both columns replay the recorded answer because no provider is called.

`bun run dev` creates `sidecar/.venv` on first run and installs Auto Ontology 1.3.0 from Git.

## Sample mode and live mode

If `SOURCE_DATABASE_URL` and `ONTOLOGY_STORE_URL` are unset, the page runs in **sample mode**. The three presets play a recorded comparison. The SQL is still executed on the sample database and graded. Joins are still read through the SQLite connector. Terms, metrics, and synonyms are a recorded semantic layer, labeled on the page.

Live mode is a Postgres source plus the ontology store. Preset questions are still offered as text, and they are not marked correct or incorrect, because an unknown schema has no known answer. The marker stays on the bundled SQLite sample. **Build ontology** runs `ingest_catalog` and `run_semantic_compilation`. The panel then shows the terms, joins, metrics, and synonyms that compilation wrote.

**Privacy.** In live mode the page says so: schema, sample row values, and query results are sent to Anthropic and Google. **Skip sample row values** sets Auto Ontology's profiling sample limit to 0 and `PREVENT_SEMANTIC_FK_DB_QUERIES`, so column values are not stored or put in a prompt. Results of a question you ask are still sent, because the agent needs them to answer. The app never prints, logs, or commits keys or `.env`.

Alembic migrations from Auto Ontology v1.3.0 are vendored at `sidecar/vendor/alembic` (they are not in the wheel). `LENS_FORCE_SAMPLE=1` keeps the recorded run even when `.env` is filled in. `LENS_MOCK_MODELS=1` runs the same pipeline against a local mock, for tests.

A compile that writes far fewer terms than catalog tables, or terms with no embedding rows, is reported on the build panel instead of as a finished ontology. Auto Ontology skips a table that raises and still returns. Tables that already have a term are not compiled again, so a partial store has to be cleared first.

An empty table, or a table whose columns are all null, used to abort inside `probe_ascending_distinct_values`: a zero-row `SELECT DISTINCT` becomes a DataFrame with no columns, and `df.iloc[:, 0]` raises `IndexError: single positional indexer is out-of-bounds`. Those tables are compiled with sample probes left off and listed on the build panel (`empty table`, `all-null columns`). Any other table that still raises is retried with sample row values off, then skipped. A few of those do not fail the build. A table whose values are all one distinct value is compiled normally.

A question such as “what’s the salary for this month?” used to return HTTP 500 when a numeric column came back as `decimal.Decimal`. Both lanes now encode result cells before the response is written: an integral decimal becomes an int, any other finite decimal a float, dates and UUIDs strings, bytea a length placeholder, and NaN or infinity null. If one lane raises, that lane’s error is the message and the other lane still renders. There is no separate streaming response; the agent’s events are consumed inside the ontology lane and returned as the same JSON.

`Skipping unknown label 'Term'` and `'ColumnAttribute'` in `expand_info` is library noise. That function only expands catalog labels (`Table`, `Column`, `SqlAttribute`, and the rest of the data layer). The retrieve tool still turns Term and ColumnAttribute hits into tables through `fetch_term_table_pairs` and `fetch_attr_column_contexts`. The warning does not drop those terms.

**Reset ontology store** drops the catalog, terms, and vectors in `ONTOLOGY_STORE_URL` and migrates it again. It refuses when that URL is the same database as `SOURCE_DATABASE_URL`. The same action from a shell, after `.env` is filled in:

```bash
sidecar/.venv/bin/python sidecar/migrate_store.py --reset
```

Restart `bun run dev` after pulling so the bridge process loads the embedding fix, then reset, then **Build ontology**.

## Tests

```bash
bun test
bun run test:py
```

Neither suite calls a model.
