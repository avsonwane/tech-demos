import { repairNote } from "./prompt.ts"
import { TOOL_NAME } from "./schema.ts"
import { PHASES, type ChatMessage, type Phase, type SkillMapUpdate } from "./types.ts"

export type AttemptResult = {
  ok: boolean
  update: SkillMapUpdate | null
  fallbackText: string
  reason: string | null
}

type ContentBlock = {
  type?: string
  text?: string
  id?: string
  name?: string
  input?: unknown
}

function isPhase(value: string): value is Phase {
  return (PHASES as readonly string[]).includes(value)
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null
  return value as Record<string, unknown>
}

export function parseUpdate(input: unknown): { ok: true; update: SkillMapUpdate } | { ok: false; reason: string } {
  const record = asRecord(input)
  if (!record) return { ok: false, reason: "skill map was not an object" }
  if (typeof record.message !== "string" || !record.message.trim()) {
    return { ok: false, reason: "message was empty" }
  }
  if (!Array.isArray(record.skills)) return { ok: false, reason: "skills was not a list" }
  if (typeof record.phase !== "string" || !isPhase(record.phase)) {
    return { ok: false, reason: "phase was not a known value" }
  }
  if (typeof record.review_due !== "boolean") return { ok: false, reason: "review_due was not a boolean" }

  const skills = []
  for (const item of record.skills) {
    const skill = asRecord(item)
    if (!skill) return { ok: false, reason: "a skill was not an object" }
    if (typeof skill.id !== "string" || !skill.id.trim()) return { ok: false, reason: "a skill id was empty" }
    if (typeof skill.name !== "string" || !skill.name.trim()) return { ok: false, reason: "a skill name was empty" }
    if (typeof skill.score !== "number" || !Number.isInteger(skill.score) || skill.score < 0 || skill.score > 5) {
      return { ok: false, reason: "a skill score was outside 0-5" }
    }
    if (typeof skill.focus !== "boolean") return { ok: false, reason: "a skill focus flag was not a boolean" }
    skills.push({
      id: skill.id.trim(),
      name: skill.name.trim(),
      score: skill.score,
      focus: skill.focus,
    })
  }

  const reviewNote = typeof record.review_note === "string" ? record.review_note : ""
  const finalRecord = asRecord(record.final_test)
  if (!finalRecord) return { ok: false, reason: "final_test was missing" }
  if (typeof finalRecord.active !== "boolean") return { ok: false, reason: "final_test.active was not a boolean" }
  if (typeof finalRecord.score !== "number" || !Number.isInteger(finalRecord.score)) {
    return { ok: false, reason: "final_test.score was not an integer" }
  }
  if (finalRecord.score < -1 || finalRecord.score > 100) {
    return { ok: false, reason: "final_test.score was outside -1 to 100" }
  }
  const summary = typeof finalRecord.summary === "string" ? finalRecord.summary.trim() : ""
  const finalTest =
    finalRecord.active || finalRecord.score >= 0
      ? { score: finalRecord.score >= 0 ? finalRecord.score : null, summary }
      : null

  return {
    ok: true,
    update: {
      message: record.message.trim(),
      skills,
      phase: record.phase,
      reviewDue: record.review_due,
      reviewNote,
      finalTest,
    },
  }
}

export function parseModelText(text: string): { ok: true; update: SkillMapUpdate } | { ok: false; reason: string } {
  let body = text.trim()
  if (body.startsWith("```")) {
    body = body.replace(/^```(?:json)?\s*/i, "").replace(/\s*```$/, "")
  }
  const start = body.indexOf("{")
  const end = body.lastIndexOf("}")
  if (start < 0 || end <= start) return { ok: false, reason: "no JSON object" }
  try {
    return parseUpdate(JSON.parse(body.slice(start, end + 1)))
  } catch {
    return { ok: false, reason: "invalid JSON" }
  }
}

function blocksOf(payload: unknown): ContentBlock[] {
  const record = asRecord(payload)
  const content = record?.content
  if (!Array.isArray(content)) return []
  return content.filter((item): item is ContentBlock => !!item && typeof item === "object")
}

export function interpretAnthropic(payload: unknown): AttemptResult & { toolUseIds: string[] } {
  const record = asRecord(payload)
  const blocks = blocksOf(payload)
  const texts = blocks
    .filter((block) => block.type === "text" && typeof block.text === "string")
    .map((block) => block.text ?? "")
  const fallbackText = texts.join("\n").trim()
  const tool = blocks.find((block) => block.type === "tool_use" && block.name === TOOL_NAME)
  const toolUseIds = blocks.filter((block) => block.type === "tool_use" && typeof block.id === "string").map((block) => block.id as string)
  const stop = typeof record?.stop_reason === "string" ? record.stop_reason : ""
  if (tool) {
    const parsed = parseUpdate(tool.input)
    if (parsed.ok) return { ok: true, update: parsed.update, fallbackText, reason: null, toolUseIds }
    const reason = stop === "max_tokens" ? "response hit max_tokens" : parsed.reason
    return { ok: false, update: null, fallbackText, reason, toolUseIds }
  }
  const reason = stop === "max_tokens" ? "response hit max_tokens" : "record_skill_map was not called"
  return { ok: false, update: null, fallbackText, reason, toolUseIds }
}

export function interpretGemini(payload: unknown): AttemptResult {
  const record = asRecord(payload)
  const candidates = Array.isArray(record?.candidates) ? record.candidates : []
  const first = asRecord(candidates[0])
  const content = asRecord(first?.content)
  const parts = Array.isArray(content?.parts) ? content.parts : []
  const texts = parts
    .map((part) => asRecord(part)?.text)
    .filter((text): text is string => typeof text === "string")
  const fallbackText = texts.join("\n").trim()
  const finish = typeof first?.finishReason === "string" ? first.finishReason : ""
  const parsed = parseModelText(fallbackText)
  if (parsed.ok) return { ok: true, update: parsed.update, fallbackText, reason: null }
  const reason = finish === "MAX_TOKENS" ? "response hit max_tokens" : parsed.reason
  return { ok: false, update: null, fallbackText, reason }
}

export type ProviderMessage = {
  role: "user" | "assistant"
  content: string | unknown
}

export function conversationMessages(history: ChatMessage[], extra: string, ack: string): ProviderMessage[] {
  return [
    { role: "user", content: extra },
    { role: "assistant", content: ack },
    ...history.map((message) => ({ role: message.role, content: message.content })),
  ]
}

export function anthropicRepair(base: ProviderMessage[], payload: unknown, reason: string): ProviderMessage[] {
  const blocks = blocksOf(payload)
  const note = repairNote(reason)
  if (blocks.some((block) => block.type === "tool_use")) {
    const results = blocks
      .filter((block) => block.type === "tool_use" && typeof block.id === "string")
      .map((block) => ({
        type: "tool_result",
        tool_use_id: block.id,
        is_error: true,
        content: note,
      }))
    return [
      ...base,
      { role: "assistant", content: blocks },
      { role: "user", content: results },
    ]
  }
  const text = blocks
    .filter((block) => block.type === "text" && typeof block.text === "string")
    .map((block) => block.text)
    .join("\n")
    .trim()
  return [
    ...base,
    { role: "assistant", content: text || " " },
    { role: "user", content: note },
  ]
}

export type GeminiContent = {
  role: "user" | "model"
  parts: { text: string }[]
}

export function geminiContents(history: ChatMessage[], extra: string, ack: string): GeminiContent[] {
  return [
    { role: "user", parts: [{ text: extra }] },
    { role: "model", parts: [{ text: ack }] },
    ...history.map((message) => ({
      role: message.role === "assistant" ? ("model" as const) : ("user" as const),
      parts: [{ text: message.content }],
    })),
  ]
}

export function geminiRepair(base: GeminiContent[], badText: string, reason: string): GeminiContent[] {
  return [
    ...base,
    { role: "model", parts: [{ text: badText || "{}" }] },
    { role: "user", parts: [{ text: repairNote(reason) }] },
  ]
}
