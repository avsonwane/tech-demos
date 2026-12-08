# Socratic Tutor

A single-user lesson page for [Jane Street's socratic-tutor skill](https://github.com/janestreet/agent_skills/tree/master/socratic-tutor). You pick a topic. The tutor asks one question at a time: a short diagnostic, a skill map scored 0–5, spaced review, and a final test.

The file `skill/SKILL.md` is the upstream skill, byte for byte, from commit `45a7e47ad18b692e0df94df5619bc38b482f3d51`. It is the system prompt. MIT, copyright 2026 Jane Street Group, LLC. See `skill/LICENSE.md` and `skill/UPSTREAM.md`.

Bookmark this demo came from: https://x.com/cyrilXBT/status/2129467123198226615

## Run

From this directory, with [Bun](https://bun.sh):

```bash
bun install
bun run dev
```

The page is http://127.0.0.1:5176. The API is http://127.0.0.1:8012. Vite proxies `/api`. Set `VITE_PORT` and `TUTOR_PORT` in `.env` if those ports are taken.

**Play sample** runs a recorded options-greeks lesson with no key. The page says it is a sample. A live lesson needs a key. Copy `.env.example` to `.env` and set `CHAT_PROVIDER` to `anthropic` (default) or `gemini`.

- `ANTHROPIC_API_KEY`, optional `ANTHROPIC_MODEL` (default `claude-sonnet-4-5`)
- `GEMINI_API_KEY`, optional `GEMINI_CHAT_MODEL` (default `gemini-3.8-flash`)

The key stays in `.env`. It is not printed or logged.

```bash
bun test
```
