# Auto Ontology SQL Lens

## Goal

A single-user page that asks one business question of a cryptic SQLite shop and shows two answers side by side: SQL written from the raw schema, and SQL written from the semantic graph NVIDIA Auto Ontology builds (terms, joins, metrics, synonyms), each executed and marked against a known answer.

## Single-user MVP

- One local SQLite database with cryptic names (`t_ord_hdr`, `cust_mstr`, `amt_x`, `flg_st`) and a declared warehouse join (`t_ord_hdr.ship_reg` → `wh_reg`) that is the wrong path for “revenue by region.”
- Three presets: revenue by region last quarter (as of 30 Nov 2026, that is Q3 2026), top customers by repeat posted orders, and churned customers. A free-text question is accepted too.
- Each lane shows the SQL, the step trail, the rows from actually running that SQL, and a correct / incorrect mark against the known answer for presets.
- A panel of the ontology: terms, joins, metrics, synonyms. Joins are read live through Auto Ontology 1.3.0’s SQLite connector (`create_connector` / `SQLiteDatabase.get_fks`). Terms, metrics, and synonyms are that library’s compiled graph when Postgres reports `semantic_layer_calculated()`; otherwise they are a recorded layer, labeled as such.
- With `ANTHROPIC_API_KEY`, the raw lane calls Claude (default `claude-sonnet-4-5`, override `ANTHROPIC_MODEL`). The ontology lane calls `auto_ontology.retrieval.text_to_sql.main.stream_agent_response` when the compiled store is up. Without a key, or without that store, the page stays in sample mode and does not invent a live model call.
- `bun run dev` creates the Python env on first run, installs Auto Ontology 1.3.0, and starts Vite plus the sidecar.

## Out of scope

The Auto Ontology web app (Next.js, Better Auth, MCP OAuth), multi-user accounts, certifying terms in a UI, Ossie import/export, KumoRFM predictions, and any database other than this sample SQLite file.

## Vertical slices

1. Scaffold Vite and the sidecar so `bun run dev` serves a page that can call `/api/health`.
2. Build the sample database and grade executed SQL against the known answers, with no model call.
3. Read joins through the real SQLite connector and show the recorded semantic layer next to them.
4. Show a preset answered both ways: SQL, steps, rows, and the mark.
5. Wire the live Claude call and `stream_agent_response` for when a key and a compiled store are both present.

## Stack

- **Vite + React + TypeScript** via `bunx create-vite` — one screen, so a second web framework would only duplicate the Python API.
- **shadcn/ui preset `sera` on the Radix base** — the minimalist preset. Initialized with `bunx shadcn@latest init` after `bunfig.toml` existed. Components added only as needed (`button`, `card`, `badge`, `textarea`, `separator`).
- **FastAPI + uvicorn** — Auto Ontology is the Python package `auto-ontology-server` 1.3.0. The browser never imports it. Vite proxies `/api` to the sidecar.
- **uv** — `bun run dev` creates `sidecar/.venv` and installs `auto-ontology-server` from `git+https://github.com/NVIDIA/auto-ontology.git@v1.3.0`. Building the `twofish` dependency needs `python3-dev` and a C compiler.
- **Auto Ontology’s own surfaces, not a reimplementation** — `auto_ontology.connectors.registry.create_connector` for SQLite, `SQLiteDatabase.get_fks` and `execute` for joins and query results, `auto_ontology.catalog.ingest.ingest_catalog` and `auto_ontology.semantic.compile.run_semantic_compilation` for a real compile, and `stream_agent_response` for a grounded answer. Compilation stores the graph in Postgres + pgvector (Alembic migrations live in the upstream repo, not in the wheel) and needs an embedding endpoint. Anthropic does not host embeddings. This environment has no API key and no Postgres, so the page ships on the recorded semantic layer and says so.

## Ports

Vite `5177`. Sidecar `8013`. Optional OpenAI-compatible bridge to Anthropic, started only for a live ontology answer, `8014`. Ports 5173–5176 and 8011–8012 are used by other apps.

## Testing and hooks

Pytest covers the known answers, the grade, the connector’s foreign keys, and the HTTP sample path. No test calls a model. `bun test` covers cell formatting and the verdict word. No git hooks: this repo has no hook runner.

## Layout

```
apps/auto-ontology-sql-lens/
  src/features/lens/     page, API client, formatting
  src/components/ui/     shadcn components actually used
  scripts/dev.ts         sidecar + Vite
  sidecar/app.py         FastAPI
  sidecar/shop.py        sample SQLite
  sidecar/gold.py        known-good SQL
  sidecar/grade.py       execute and compare
  sidecar/ontology.py    connector joins + semantic layer
  sidecar/sample_answers.py
  sidecar/live_answer.py Claude and stream_agent_response
  sidecar/compile_graph.py
  sidecar/fixtures/
  sidecar/tests/
```

## Deferred

- Standing up Postgres, pgvector, and the upstream Alembic migrations inside `bun run dev`.
- A local embedding and rerank process. Point `EMBED_*` and `RERANK_*` at an OpenAI-compatible endpoint when compiling for real.
- MCP sign-in against the Next.js app. The grounded lane calls the same agent the MCP `ask_question` tool calls.
- Saving questions, charts, and multi-turn chat.

## Pull request base

`main`.

## Live follow-up

The owner runs this against their own Postgres HRMS, with `ANTHROPIC_API_KEY` and `GEMINI_API_KEY`. `SOURCE_DATABASE_URL` is opened read-only. `ONTOLOGY_STORE_URL` is a separate pgvector database; `docker compose up -d` can start it. Vendored Alembic migrations from Auto Ontology v1.3.0 create the store. Build ontology calls `ingest_catalog` and `run_semantic_compilation`. Gemini embeddings go through a local bridge because the library sends NVIDIA `extra_body` fields and does not set `dimensions`, while the store is 2048-d. The bridge also fills the `index` Gemini omits when it is 0, and normalizes truncated `gemini-embedding-001` vectors. A compile that writes far fewer terms than tables, or no embeddings, is shown as incomplete. Reset ontology store rebuilds a partial store. Unknown schemas are not graded. Skip sample row values uses the library's profiling limit and `PREVENT_SEMANTIC_FK_DB_QUERIES`. Empty and all-null tables are compiled with those probes off and listed on the build panel; a table that still raises is retried without sample values, then skipped, and a few skips do not fail the build. Query rows are encoded before JSON (Decimal, date, UUID, bytea, NaN) so one lane cannot 500 the ask response. `CHAT_PROVIDER` selects Anthropic or Gemini for the SQL-writing model (default Anthropic, Gemini Pro `gemini-3.1-pro-preview`, Flash `gemini-3.8-flash` optional). Embeddings stay on `gemini-embedding-001`. Compare runs one question on both providers and both lanes.
