import { join } from "node:path"
import { existsSync, readFileSync } from "node:fs"

import {
  anthropicRepair,
  conversationMessages,
  geminiContents,
  geminiRepair,
  interpretAnthropic,
  interpretGemini,
} from "../src/features/tutor/parse.ts"
import { EXTRA_ACK, extraMessage, systemPrompt } from "../src/features/tutor/prompt.ts"
import { buildAnthropicRequest, buildGeminiRequest, DEFAULT_ANTHROPIC_MODEL, DEFAULT_GEMINI_MODEL } from "../src/features/tutor/providers.ts"
import { redact } from "../src/features/tutor/redact.ts"
import { isSkillMap, reduceSkillMap } from "../src/features/tutor/reduce.ts"
import { resolveStructured } from "../src/features/tutor/resolve.ts"
import { sampleTurn } from "../src/features/tutor/sample.ts"
import type { ChatMessage, SkillMap, SkillMapUpdate, TurnRequest, TurnResponse } from "../src/features/tutor/types.ts"

const ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"

function loadEnvFile(file: string): void {
  if (!existsSync(file)) return
  for (const line of readFileSync(file, "utf8").split("\n")) {
    const trimmed = line.trim()
    if (!trimmed || trimmed.startsWith("#")) continue
    const eq = trimmed.indexOf("=")
    if (eq < 0) continue
    const key = trimmed.slice(0, eq).trim()
    if (!key || process.env[key] !== undefined) continue
    let value = trimmed.slice(eq + 1).trim()
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1)
    }
    process.env[key] = value
  }
}

loadEnvFile(join(import.meta.dirname, "..", ".env"))

type ProviderId = "anthropic" | "gemini"

function providerId(env: NodeJS.ProcessEnv): ProviderId | null {
  const raw = (env.CHAT_PROVIDER ?? "anthropic").trim().toLowerCase()
  if (raw === "anthropic" || raw === "") return "anthropic"
  if (raw === "gemini") return "gemini"
  return null
}

function modelFor(provider: ProviderId, env: NodeJS.ProcessEnv): string {
  if (provider === "gemini") return (env.GEMINI_CHAT_MODEL ?? "").trim() || DEFAULT_GEMINI_MODEL
  return (env.ANTHROPIC_MODEL ?? "").trim() || DEFAULT_ANTHROPIC_MODEL
}

function apiKey(provider: ProviderId, env: NodeJS.ProcessEnv): string {
  const name = provider === "gemini" ? "GEMINI_API_KEY" : "ANTHROPIC_API_KEY"
  return (env[name] ?? "").trim()
}

class HttpError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  })
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null
  return value as Record<string, unknown>
}

function readTurn(body: unknown): TurnRequest {
  const record = asRecord(body)
  if (!record) throw new HttpError(400, "The request was empty.")
  if (typeof record.topic !== "string" || !record.topic.trim() || record.topic.length > 120) {
    throw new HttpError(400, "Topic needs 1 to 120 characters.")
  }
  if (typeof record.sample !== "boolean") throw new HttpError(400, "Sample needs to be true or false.")
  if (typeof record.message !== "string" || !record.message.trim() || record.message.length > 8000) {
    throw new HttpError(400, "Message needs 1 to 8000 characters.")
  }
  if (!Array.isArray(record.history) || record.history.length > 40) {
    throw new HttpError(400, "History is too long.")
  }
  const history: ChatMessage[] = []
  for (const item of record.history) {
    const message = asRecord(item)
    if (!message) throw new HttpError(400, "A history entry was not an object.")
    if (message.role !== "user" && message.role !== "assistant") {
      throw new HttpError(400, "A history role was not recognized.")
    }
    if (typeof message.content !== "string") throw new HttpError(400, "A history entry had no text.")
    history.push({ role: message.role, content: message.content })
  }
  if (!isSkillMap(record.map)) throw new HttpError(400, "The skill map was not valid.")
  return {
    topic: record.topic.trim(),
    sample: record.sample,
    history,
    map: record.map,
    message: record.message.trim(),
  }
}

async function postJson(url: string, headers: Record<string, string>, body: unknown, secrets: string[]): Promise<unknown> {
  let response: Response
  try {
    response = await fetch(url, { method: "POST", headers, body: JSON.stringify(body) })
  } catch (error) {
    const detail = error instanceof Error ? error.message : "network error"
    throw new Error(redact(`The model could not be reached (${detail}).`, secrets))
  }
  const text = await response.text()
  if (!response.ok) {
    throw new Error(redact(`The model returned HTTP ${response.status}.`, secrets))
  }
  try {
    return JSON.parse(text)
  } catch {
    throw new Error("The model returned a response that was not JSON.")
  }
}

function pack(
  resolved: { update: SkillMapUpdate | null; message: string; repaired: boolean; warning: string | null },
  prev: SkillMap,
  mode: TurnResponse["mode"],
  modeLabel: string,
): TurnResponse {
  return {
    message: resolved.message,
    map: reduceSkillMap(prev, resolved.update),
    mode,
    modeLabel,
    repaired: resolved.repaired,
    warning: resolved.warning,
    sampleReply: null,
    sampleDone: false,
  }
}

async function liveTurn(request: TurnRequest, history: ChatMessage[]): Promise<TurnResponse> {
  const provider = providerId(process.env)
  if (!provider) throw new HttpError(400, "CHAT_PROVIDER must be anthropic or gemini.")
  const key = apiKey(provider, process.env)
  if (!key) {
    const name = provider === "gemini" ? "GEMINI_API_KEY" : "ANTHROPIC_API_KEY"
    throw new HttpError(400, `No ${name} in .env. The sample session runs without a key.`)
  }
  const secrets = [key]
  const system = systemPrompt()
  const extra = extraMessage(provider)
  const model = modelFor(provider, process.env)
  if (provider === "anthropic") {
    const base = conversationMessages(history, extra, EXTRA_ACK)
    let lastPayload: unknown = null
    const resolved = await resolveStructured(async (repair) => {
      const messages = repair ? anthropicRepair(base, lastPayload, repair.reason) : base
      const body = buildAnthropicRequest({ model, system, messages })
      lastPayload = await postJson(
        ANTHROPIC_URL,
        {
          "content-type": "application/json",
          "x-api-key": key,
          "anthropic-version": "2023-06-01",
        },
        body,
        secrets,
      )
      return interpretAnthropic(lastPayload)
    })
    if (resolved.callFailed) throw new HttpError(502, resolved.message)
    return pack(resolved, request.map, "anthropic", `Claude · ${model}`)
  }

  const base = geminiContents(history, extra, EXTRA_ACK)
  const resolved = await resolveStructured(async (repair) => {
    const contents = repair ? geminiRepair(base, repair.fallbackText, repair.reason) : base
    const body = buildGeminiRequest({ system, contents })
    const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`
    return interpretGemini(
      await postJson(url, { "content-type": "application/json", "x-goog-api-key": key }, body, secrets),
    )
  })
  if (resolved.callFailed) throw new HttpError(502, resolved.message)
  return pack(resolved, request.map, "gemini", `Gemini · ${model}`)
}

function sampleResponse(request: TurnRequest, history: ChatMessage[]): TurnResponse {
  const index = history.filter((message) => message.role === "assistant").length
  const turn = sampleTurn(index)
  if (!turn) {
    return {
      message: "The recorded session is over. Start again from the topic screen to replay it.",
      map: request.map,
      mode: "sample",
      modeLabel: "Sample",
      repaired: false,
      warning: null,
      sampleReply: null,
      sampleDone: true,
    }
  }
  return {
    message: turn.tutor,
    map: reduceSkillMap(request.map, turn.update),
    mode: "sample",
    modeLabel: "Sample",
    repaired: false,
    warning: null,
    sampleReply: turn.sampleReply,
    sampleDone: turn.done,
  }
}

function healthBody() {
  const raw = (process.env.CHAT_PROVIDER ?? "anthropic").trim().toLowerCase() || "anthropic"
  const provider = providerId(process.env)
  return {
    provider: provider ?? raw,
    model: provider ? modelFor(provider, process.env) : null,
    configured: provider ? apiKey(provider, process.env).length > 0 : false,
    sampleReady: true,
  }
}

async function handle(req: Request): Promise<Response> {
  const url = new URL(req.url)
  if (req.method === "GET" && url.pathname === "/api/health") return json(healthBody())
  if (req.method === "POST" && url.pathname === "/api/turn") {
    let body: unknown
    try {
      body = await req.json()
    } catch {
      return json({ error: "The request was not JSON." }, 400)
    }
    const request = readTurn(body)
    const history = [...request.history, { role: "user" as const, content: request.message }]
    const response = request.sample ? sampleResponse(request, history) : await liveTurn(request, history)
    return json(response)
  }
  return json({ error: "Not found." }, 404)
}

const port = Number(process.env.TUTOR_PORT || "8012")
if (!Number.isInteger(port) || port < 1 || port > 65535) {
  throw new Error("TUTOR_PORT must be a TCP port.")
}

if (import.meta.main) {
  Bun.serve({
    hostname: "127.0.0.1",
    port,
    async fetch(req) {
      try {
        return await handle(req)
      } catch (error) {
        if (error instanceof HttpError) return json({ error: error.message }, error.status)
        const message = error instanceof Error ? error.message : "The tutor hit an unexpected error."
        const secrets = [apiKey("anthropic", process.env), apiKey("gemini", process.env)].filter(Boolean)
        return json({ error: redact(message, secrets) }, 500)
      }
    },
  })
  console.log(`Tutor http://127.0.0.1:${port}`)
}
