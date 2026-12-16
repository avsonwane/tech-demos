# Harness audit lens

A single-user page for the anti-patterns in [Unhobbling agent harnesses](https://claude.dev/blog/unhobbling-agent-harnesses/). Paste a system prompt and a harness config, or load a preset. The page runs Anthropic’s `harness-audit` and `prompt-audit` guides through the Claude API and lists what they find: the pattern, an evidence quote, why it hurts, a severity, and a unified diff. Apply all writes the revised prompt and config. A two-ticket support desk then runs once on the original and once on the revision.

The guides are vendored byte for byte from [anthropics/skills](https://github.com/anthropics/skills) commit `c82f95bc9d46711013adb11f692bcd915f559ce0`. See `vendor/anthropics-skills/UPSTREAM.md`. They are Apache 2.0 (`LICENSE.txt` in that folder). The app does not edit them. A short second message tells the model to call a tool with the report.

Bookmark this demo came from: https://x.com/ClaudeDevs/status/2130377920824877172

## Run

From this directory, with [Bun](https://bun.sh):

```bash
bun install
bun run dev
```

The page is http://127.0.0.1:5177. The API is http://127.0.0.1:8013. Vite proxies `/api`. Set `VITE_PORT` and `HARNESS_PORT` in `.env` if those ports are taken. These are not the Buffett Lens ports (5175 and 8011) or 5176 and 8012.

**Load sample recording** fills the support-desk preset with a saved audit and a saved before/after. It does not call Claude and does not need a key. The banner says it is a sample. The dollars are computed from the recorded token counts and the price table on the page.

Copy `.env.example` to `.env` for a live audit or a live comparison. `ANTHROPIC_MODEL` defaults to `claude-sonnet-4-5`. The key is not printed or sent to the browser.

```bash
bun test
```

## What the comparison measures

Two tickets. Order 1042 is a cracked mug delivered 3 days ago (refund 2400 cents). Order 1043 is a change of mind at 80 days (decline). The page shows how many model calls the run will stop after. The cap for both sides together is 20. Input and output tokens, cache tokens, latency, and whether each answer was correct are on the card. Cost is an estimate from those tokens and the editable price table (Sonnet 4.5 list prices by default), not an invoice.

The toy loop always sends `tool_choice` `auto`, including when a pasted config says `any`.

## Limits

The guides tell the model to open sibling files such as `model-migration.md`. Those files are not in this app. The output note says to judge from the pasted guide and the two files. A live audit can still hedge. The sample does not.

The comparison is a two-ticket probe, not the blog’s 44-ticket bench. A run that spends its call budget is marked stopped, not as a finished desk.
