# Socratic Tutor

## Goal

A single-user page that teaches one topic the way Jane Street's socratic-tutor skill specifies: a short diagnostic, a skill map scored 0–5, one question at a time, spaced review, and a final test.

## Single-user MVP

- The vendored file `skill/SKILL.md` is the upstream skill, byte for byte, from [janestreet/agent_skills](https://github.com/janestreet/agent_skills/tree/master/socratic-tutor) at commit `45a7e47ad18b692e0df94df5619bc38b482f3d51` (the file blob is unchanged since `7c6715c29548a3b39d4a9545c698ee4fd17a7213`). `skill/LICENSE.md` is the upstream MIT license. `skill/UPSTREAM.md` records the SHA, the source URL, and the copyright line. The skill text is the system prompt with no edits. A short, labeled extra message asks the model to mirror the map into a tool or JSON object. That note is not part of the system prompt.
- Topic screen: presets for options greeks, Bayesian probability, and SQL joins, plus a free-text topic. Starting sends "Teach me …" so the skill's intent guard sees a lesson, not a one-off question.
- Diagnostic, then the teaching loop. The transcript shows one tutor turn at a time. A side panel lists each subskill at 0–5 and updates when a turn's structured map is accepted. A spaced-review indicator lights when that turn is a review. The mastery quiz ends with a score and a short summary of weak spots.
- Structured map: Anthropic tool `record_skill_map` with `strict: true` and `tool_choice` exactly `{"type":"auto"}` (Sonnet 5.5 rejects `tool` and `any`). Gemini uses JSON mode and `responseSchema`. One repair retry on a missing or invalid payload. If the retry fails, the chat shows whatever tutor text exists and keeps the previous map.
- `CHAT_PROVIDER` is `anthropic` (default) or `gemini`. Keys are `ANTHROPIC_API_KEY` and `GEMINI_API_KEY`, read from a gitignored `.env`. Models default to `claude-sonnet-4-5` and `gemini-3.8-flash`. Keys are never printed or logged.
- Sample mode is a recorded options-greeks lesson. It runs with no keys, is labeled as a sample on the page, and still walks diagnostic, map updates, a review, and the final test.

## Out of scope

Accounts, saved transcripts, multiple simultaneous learners, editing the skill, streaming tokens, and any provider besides Anthropic and Gemini. No second app. No files outside `apps/socratic-tutor/` except one `tracking/seen-bookmarks.json` entry.

## Vertical slices

1. Pure modules: load the system prompt as the raw skill file, reduce a skill-map update into the panel state, and parse Anthropic tool input or Gemini JSON with a single repair plan. Tests cover the reducer, the parser, and prompt equality.
2. Bun API: sample turns with no network; live turns call the selected provider and never log the key.
3. The page: topic pick, transcript, skill map, review indicator, final-test summary, sample banner.

## Stack

- **Vite + React + TypeScript** via `bunx create-vite` (react-ts, install skipped). One screen. A FastAPI sidecar would split the tested logic across two languages, and there is no Python library to wrap. Next.js is more framework than this page needs.
- **shadcn/ui preset Sera** (`radix-sera`), the same minimalist preset as the other demos. Components added as needed: button, card, input, textarea, badge, separator.
- **Bun.serve** on `127.0.0.1:8012`. Vite on `5176` proxies `/api`. Those ports sit past the other demos (`5173`/`8000`, `5174`/`8010`, `5175`/`8011`).
- **`bunfig.toml`** with `[install] minimumReleaseAge = 259200`, written before `bun install`.
- **`bun test`** for the reducer, the parser, and the system prompt. No git hooks: the repo has no hook runner.

## Layout

```
apps/socratic-tutor/
  skill/SKILL.md            upstream bytes
  skill/LICENSE.md          upstream MIT license
  skill/UPSTREAM.md         commit SHA and attribution
  src/features/tutor/       reducer, parser, prompt, sample script, request builders
  src/features/session/     the page
  server/index.ts           Bun.serve
  scripts/dev.ts            API + Vite
```

## Deferred

- Token streaming. The panel needs a finished tool or JSON payload, so the turn completes before the reply is shown.
- Persisting "save state" / "resume from" across browser reloads. The skill's commands still go to the model as ordinary chat text.
- Raising or lowering levels inside the reducer. The skill's strictness stays in the prompt. The reducer only accepts a well-formed 0–5 map and otherwise keeps the previous one.
