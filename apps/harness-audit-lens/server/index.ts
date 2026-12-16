import { readFileSync } from "node:fs"
import { join } from "node:path"
import { pairBudget } from "../src/lib/budget"
import { messageBody, runComparison, type ModelRequest } from "../src/lib/loop"
import { readHarnessFlags } from "../src/lib/flags"
import { runStructuredAudit } from "../src/lib/run-audit"
import {
  extractAnthropicError,
  redactSecrets,
  type AnthropicError,
  type ContentBlock,
  type Finding,
} from "../src/lib/structured"

const appRoot = join(import.meta.dirname, "..")
const vendor = join(appRoot, "vendor/anthropics-skills")
const DEFAULT_MODEL = "claude-sonnet-4-5"
const MAX_CHARS = 100_000

loadEnv(join(appRoot, ".env"))

const port = portNumber(process.env.HARNESS_PORT, 8013)
const model = (process.env.ANTHROPIC_MODEL ?? "").trim() || DEFAULT_MODEL
const apiKey = (process.env.ANTHROPIC_API_KEY ?? "").trim()

const server = Bun.serve({
  hostname: "127.0.0.1",
  port,
  async fetch(req) {
    const url = new URL(req.url)
    try {
      if (req.method === "GET" && url.pathname === "/api/health") {
        return json({ ok: true, hasKey: apiKey.length > 0, model, apiPort: port })
      }
      if (req.method === "POST" && url.pathname === "/api/audit") {
        return await audit(await readBody(req))
      }
      if (req.method === "POST" && url.pathname === "/api/compare") {
        return await compare(await readBody(req))
      }
      return json({ ok: false, error: { type: "not_found", message: "No such route." } }, 404)
    } catch (error) {
      const message = redactSecrets(error instanceof Error ? error.message : "The request failed.", apiKey)
      return json({ ok: false, error: { type: "internal_error", message } }, 500)
    }
  },
})

console.log(`API http://127.0.0.1:${server.port}`)
console.log(apiKey ? `Claude model ${model}. API key is set.` : "No ANTHROPIC_API_KEY. Sample mode still runs.")

async function audit(body: unknown): Promise<Response> {
  const parsed = pasted(body)
  if (!parsed.ok) return json({ ok: false, error: parsed.error }, 400)
  if (!apiKey) {
    return json(
      {
        ok: false,
        error: {
          type: "missing_api_key",
          message: "Set ANTHROPIC_API_KEY in .env. Sample mode does not need a key.",
        },
      },
      400,
    )
  }
  const findings: (Finding & { audit: "harness" | "prompt" })[] = []
  const summaries: string[] = []
  for (const which of ["harness", "prompt"] as const) {
    const guide = readFileSync(join(vendor, `${which}-audit.md`), "utf8")
    const result = await runStructuredAudit({
      guide,
      model,
      systemPrompt: parsed.systemPrompt,
      harness: parsed.harness,
      complete: (request) => complete(request),
    })
    if (!result.ok) {
      return json({ ok: false, error: result.error, findings, summary: summaries.join("\n\n") })
    }
    summaries.push(result.report.summary)
    for (const finding of result.report.findings) findings.push({ ...finding, audit: which })
  }
  return json({ ok: true, findings, summary: summaries.filter(Boolean).join("\n\n") })
}

async function compare(body: unknown): Promise<Response> {
  if (!body || typeof body !== "object") {
    return json({ ok: false, error: { type: "invalid_request", message: "Send the original and revised text." } }, 400)
  }
  const record = body as Record<string, unknown>
  const fields = ["systemPrompt", "harness", "revisedPrompt", "revisedHarness"] as const
  const text: Record<(typeof fields)[number], string> = {
    systemPrompt: "",
    harness: "",
    revisedPrompt: "",
    revisedHarness: "",
  }
  for (const field of fields) {
    const value = record[field]
    if (typeof value !== "string" || !value.trim()) {
      return json({ ok: false, error: { type: "invalid_request", message: `Missing ${field}.` } }, 400)
    }
    if (value.length > MAX_CHARS) {
      return json({ ok: false, error: { type: "invalid_request", message: `${field} is too long.` } }, 400)
    }
    text[field] = value
  }
  if (!apiKey) {
    return json(
      {
        ok: false,
        error: {
          type: "missing_api_key",
          message: "Set ANTHROPIC_API_KEY in .env. The sample comparison does not need a key.",
        },
      },
      400,
    )
  }
  const pair = pairBudget(readHarnessFlags(text.harness), readHarnessFlags(text.revisedHarness))
  if (!pair.ok) {
    return json(
      {
        ok: false,
        error: {
          type: "call_cap",
          message: `This pair stops after ${pair.original} + ${pair.revised} model calls. The cap is ${pair.cap}.`,
        },
      },
      400,
    )
  }
  const result = await runComparison({
    ...text,
    client: {
      async complete(request: ModelRequest) {
        const response = await anthropic(messageBody(model, request))
        if (!response.ok) return response
        return { ok: true, response: { content: response.content, usage: response.usage } }
      },
    },
  })
  if (!result.ok) return json(result, result.error.type === "call_cap" ? 400 : 502)
  return json({ ok: true, ...result, budget: pair })
}

function pasted(body: unknown): { ok: true; systemPrompt: string; harness: string } | { ok: false; error: AnthropicError } {
  if (!body || typeof body !== "object") {
    return { ok: false, error: { type: "invalid_request", message: "Send a system prompt and a harness." } }
  }
  const record = body as Record<string, unknown>
  const systemPrompt = record.systemPrompt
  const harness = record.harness
  if (typeof systemPrompt !== "string" || !systemPrompt.trim() || typeof harness !== "string" || !harness.trim()) {
    return { ok: false, error: { type: "invalid_request", message: "Paste a system prompt and a harness." } }
  }
  if (systemPrompt.length > MAX_CHARS || harness.length > MAX_CHARS) {
    return { ok: false, error: { type: "invalid_request", message: "The paste is too long." } }
  }
  return { ok: true, systemPrompt, harness }
}

async function complete(
  body: Record<string, unknown>,
): Promise<{ ok: true; content: ContentBlock[] } | { ok: false; error: AnthropicError }> {
  const response = await anthropic(body)
  if (!response.ok) return response
  return { ok: true, content: response.content as ContentBlock[] }
}

async function anthropic(body: Record<string, unknown>): Promise<
  | { ok: true; content: Record<string, unknown>[]; usage: { inputTokens: number; outputTokens: number; cacheWriteTokens: number; cacheReadTokens: number } }
  | { ok: false; error: AnthropicError }
> {
  let response: Response
  try {
    response = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: {
        "content-type": "application/json",
        "x-api-key": apiKey,
        "anthropic-version": "2023-06-01",
      },
      body: JSON.stringify(body),
    })
  } catch (error) {
    const message = redactSecrets(error instanceof Error ? error.message : "The request failed.", apiKey)
    return { ok: false, error: { type: "connection_error", message } }
  }
  let payload: unknown
  try {
    payload = await response.json()
  } catch {
    return { ok: false, error: { type: "api_error", message: `HTTP ${response.status} with no JSON body.` } }
  }
  if (!response.ok) {
    const error = extractAnthropicError(response.status, payload)
    return { ok: false, error: { type: error.type, message: redactSecrets(error.message, apiKey) } }
  }
  const record = payload as { content?: Record<string, unknown>[]; usage?: Record<string, number> }
  const usage = record.usage ?? {}
  return {
    ok: true,
    content: record.content ?? [],
    usage: {
      inputTokens: usage.input_tokens ?? 0,
      outputTokens: usage.output_tokens ?? 0,
      cacheWriteTokens: usage.cache_creation_input_tokens ?? 0,
      cacheReadTokens: usage.cache_read_input_tokens ?? 0,
    },
  }
}

async function readBody(req: Request): Promise<unknown> {
  try {
    return await req.json()
  } catch {
    return null
  }
}

function json(body: unknown, status = 200): Response {
  return Response.json(body, { status })
}

function portNumber(raw: string | undefined, fallback: number): number {
  const text = (raw ?? "").trim()
  if (!text) return fallback
  const value = Number(text)
  if (!Number.isInteger(value) || value < 1 || value > 65535) {
    throw new Error(`HARNESS_PORT must be a TCP port. Got ${text}.`)
  }
  return value
}

function loadEnv(file: string): void {
  let text = ""
  try {
    text = readFileSync(file, "utf8")
  } catch {
    return
  }
  for (const line of text.split("\n")) {
    const trimmed = line.trim()
    if (!trimmed || trimmed.startsWith("#")) continue
    const eq = trimmed.indexOf("=")
    if (eq < 0) continue
    const key = trimmed.slice(0, eq).trim()
    if (!key || process.env[key] !== undefined) continue
    let value = trimmed.slice(eq + 1).trim()
    if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) {
      value = value.slice(1, -1)
    }
    process.env[key] = value
  }
}
