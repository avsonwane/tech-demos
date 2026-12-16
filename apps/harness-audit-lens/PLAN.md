# Harness Audit Lens

## Goal

A single-user page that pastes an agent system prompt and harness config, runs Anthropic’s `harness-audit` and `prompt-audit` guides through the Claude API, and shows each anti-pattern with a readable unified diff you can apply, then compares a tiny support-desk loop before and after on tokens, calls, latency, cost, and correctness.

## Single-user MVP

- One page. Paste a system prompt and a harness config (JSON, YAML, or plain text), or load one of three presets.
- Preset “Support desk” matches the blog’s toy: a refund policy that should stay, plus a verify-after-refund line, a per-tool-call reviewer, boosters (`CRITICAL` / `MUST` / “be extra careful”), and a `<brainstorm>` step-by-step scaffold. Preset “Specialist desk” forces fact-finding through a specialist. Preset “Budget desk” adds a shown token budget and the same scaffolds without the reviewer.
- **Audit.** Two Claude requests. Each request’s instructions are the vendored guide, byte for byte, as its own content block. A separate short message says how to report: call `record_audit` (name, evidence quote, why it hurts, severity, unified diff). `tool_choice` is `{"type":"auto"}`. The tool schema is strict. Fenced JSON is accepted if there is no tool call. One repair retry. A failure returns Anthropic `error.type` and `error.message` and does not throw.
- **Findings.** List with severity, the quote, why it hurts, and a colored unified diff. Apply all (and apply one) writes the revised prompt and config. A hunk that does not match is skipped and named.
- **Comparison.** Two support tickets with a fixed order table and a known refund-or-decline answer. The page shows the expected model-call count before the run. A hard cap of 16 model calls covers both sides. The loop is short: `max_tokens` 220 on the agent, lower on a reviewer or specialist, two tickets. The original and the revised text each run once. The loop reads three booleans from the config (`reviewEveryToolCall`, `relookupAfterRefundOrEscalation`, `requireSpecialistForFacts`) and otherwise lets the model follow the prompt. Results: input and output tokens, model calls, latency, estimated cost, and whether each ticket’s action was correct.
- **Cost.** An editable price table, labeled as a list-price estimate, not an invoice. Defaults are Claude Sonnet 4.5 standard global prices from Anthropic’s list: $3 / MTok input, $15 / MTok output, $3.75 cache write, $0.30 cache read. Cost is computed from the run’s token counts and the table.
- **Sample.** Preset “Support desk” has a recorded audit and a recorded comparison stored in the app. The page labels them sample. No key required. Editing the price table recomputes the sample’s dollars from the recorded token counts.
- **Config.** `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` (default `claude-sonnet-4-5`) from a gitignored `.env`. `.env.example` ships the names empty. The key is never logged or sent to the browser.
- **Run.** `bun run dev` starts the API and the page. Page `http://127.0.0.1:5177`. API `http://127.0.0.1:8013`. Override with `VITE_PORT` and `HARNESS_PORT`.

## Out of scope

Accounts, saved runs, a repository walker, and the rest of the `claude-api` skill (`model-migration.md` and the other guides the audits cite). No edits outside `apps/harness-audit-lens/` except one `built` entry in `tracking/seen-bookmarks.json`, which is how the earlier demos were recorded. No second app.

## Vertical slices

1. Pure functions and tests: vendored guide bytes are the exact block the request sends; unified diff apply; structured-output parse, fence strip, and one repair decision; cost math; call estimate and the 16-call cap; sample diffs applied to the support-desk preset flip the three booleans.
2. API: health, presets, sample, audit, and compare. Audit and compare call Claude only when a key is set. Errors stay JSON.
3. The page: presets, paste, findings with diffs, apply, price table, expected calls, before/after, and the sample banner.

## Stack

- **Vite + React + TypeScript** via `bunx create-vite --template react-ts --no-immediate --no-interactive`. One screen. Next.js would add a framework this page does not use. A Python sidecar would split the tested TypeScript (diffs, cost, parsing) across two runtimes.
- **Bun.serve** in `server/index.ts` for the API. A handful of routes does not need Hono. `scripts/dev.ts` spawns that process and Vite, the same shape as the other demos.
- **shadcn/ui preset Sera** (`radix-sera`, taupe), the minimalist preset the other demos already use. Components added as the page needs them.
- **`diff` (jsdiff)** for `parsePatch` / `applyPatch`, with a small wrapper that returns a miss instead of throwing. Fuzzy apply is for model diffs; the sample fixtures apply with no fuzz. Rendering is a monospace line coloring of the unified diff, not a second diff widget.
- **`bunfig.toml`** with `[install] minimumReleaseAge = 259200`, written before `bun install`.
- **`bun test`** for the pure functions. No git hooks: the repo has no hook runner.

## Upstream

Vendored byte for byte from [anthropics/skills](https://github.com/anthropics/skills) commit `c82f95bc9d46711013adb11f692bcd915f559ce0` (2026-12-04, “Update claude-api skill: harness audit, vision, and SDK examples”):

- `skills/claude-api/shared/harness-audit.md`
- `skills/claude-api/shared/prompt-audit.md`
- `skills/claude-api/LICENSE.txt` (Apache 2.0). The repository root has no `LICENSE` file.

The blog https://claude.dev/blog/unhobbling-agent-harnesses/ and the bookmark https://x.com/ClaudeDevs/status/2130377920824877172 both resolve. The guide paths in the task are the current ones.

## Comparison budget

The page shows the stop count before a live run. Two tickets. Each ticket may take a lookup, an action, and a reply (3). A per-tool reviewer adds 2, the post-refund relookup adds 1, and a mandatory specialist adds 1. The support-desk preset stops after 12 model calls, and the sample revision stops after 6, 18 total. The cap is 20. The button does not start a pair over the cap. Agent `max_tokens` is at most 220. A reviewer call uses 32, a specialist call 120. Audit calls are separate: the page says it will make 2 and send the full guides.

## Layout

```
apps/harness-audit-lens/
  vendor/anthropics-skills/   the two guides, LICENSE.txt, UPSTREAM.md
  src/lib/                    diff, cost, parse, flags, estimate, presets, sample
  src/features/audit/         the page
  src/components/ui/          shadcn components actually used
  server/index.ts             Bun.serve
  scripts/dev.ts              API + Vite
```

## Testing

`bun test` covers guide bytes versus the request block, diff apply (hit, miss, both files), fence stripping and the repair decision, Anthropic error extraction, and cost math including cache tokens. No test calls Claude.

## Deferred

- Walking a real repo the way `/claude-api harness-audit` does, including the sibling guides it tells the model to open.
- Prompt caching on the guide prefix.
- Streaming, accounts, and saving runs.
- Per-finding evals beyond the two-ticket probe.
- A full YAML parser. Flat `key: value` lines and JSON cover the presets.
