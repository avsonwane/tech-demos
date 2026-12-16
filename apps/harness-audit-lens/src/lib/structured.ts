import { stripFences } from "./text"

export type Severity = "high" | "medium" | "low"

export type Finding = {
  name: string
  location: string
  evidence: string
  why: string
  severity: Severity
  action: string
  diff: string
}

export type AuditReport = {
  findings: Finding[]
  summary: string
}

export type AnthropicError = { type: string; message: string }

export type ContentBlock = {
  type: string
  text?: string
  name?: string
  id?: string
  input?: unknown
}

export function extractAnthropicError(status: number, body: unknown): AnthropicError {
  if (body && typeof body === "object") {
    const record = body as Record<string, unknown>
    const nested = record.error
    if (nested && typeof nested === "object") {
      const error = nested as Record<string, unknown>
      return {
        type: typeof error.type === "string" && error.type ? error.type : "api_error",
        message: typeof error.message === "string" && error.message ? error.message : `HTTP ${status}`,
      }
    }
    if (typeof record.type === "string" && typeof record.message === "string" && record.type !== "message") {
      return { type: record.type, message: record.message }
    }
  }
  return { type: "api_error", message: `HTTP ${status}` }
}

export function redactSecrets(text: string, secret?: string): string {
  let out = text
  if (secret && secret.length > 6) out = out.split(secret).join("[redacted]")
  return out.replace(/sk-ant-[A-Za-z0-9_-]+/g, "[redacted]")
}

export function parseAuditReport(payload: unknown): { ok: true; report: AuditReport } | { ok: false; reason: string } {
  let value = payload
  if (typeof value === "string") {
    const stripped = stripFences(value).trim()
    try {
      value = JSON.parse(stripped) as unknown
    } catch {
      const start = stripped.indexOf("{")
      const end = stripped.lastIndexOf("}")
      if (start < 0 || end <= start) return { ok: false, reason: "The reply was not JSON." }
      try {
        value = JSON.parse(stripped.slice(start, end + 1)) as unknown
      } catch {
        return { ok: false, reason: "The reply was not JSON." }
      }
    }
  }
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return { ok: false, reason: "The audit report was not an object." }
  }
  const record = value as Record<string, unknown>
  if (!Array.isArray(record.findings)) return { ok: false, reason: "The audit report had no findings array." }
  const findings: Finding[] = []
  for (const item of record.findings) {
    const parsed = parseFinding(item)
    if (!parsed.ok) return parsed
    findings.push(parsed.finding)
  }
  const summary = typeof record.summary === "string" ? record.summary : ""
  return { ok: true, report: { findings, summary } }
}

export function decideParse(
  content: ContentBlock[] | undefined,
  alreadyRetried: boolean,
):
  | { action: "accept"; report: AuditReport }
  | { action: "repair"; reason: string }
  | { action: "fail"; error: AnthropicError } {
  const blocks = content ?? []
  const tool = blocks.find((block) => block.type === "tool_use" && block.name === "record_audit")
  const parsed = tool ? parseAuditReport(tool.input) : parseText(blocks)
  if (parsed.ok) return { action: "accept", report: parsed.report }
  if (alreadyRetried) {
    return {
      action: "fail",
      error: {
        type: "invalid_audit_output",
        message: `The audit reply was still not a valid record_audit call after one retry. ${parsed.reason}`,
      },
    }
  }
  return { action: "repair", reason: parsed.reason }
}

function parseText(blocks: ContentBlock[]): { ok: true; report: AuditReport } | { ok: false; reason: string } {
  const text = blocks
    .filter((block) => block.type === "text" && typeof block.text === "string")
    .map((block) => block.text ?? "")
    .join("\n")
  if (!text.trim()) return { ok: false, reason: "The reply had no tool call and no text." }
  return parseAuditReport(text)
}

function parseFinding(item: unknown): { ok: true; finding: Finding } | { ok: false; reason: string } {
  if (!item || typeof item !== "object") return { ok: false, reason: "A finding was not an object." }
  const record = item as Record<string, unknown>
  const name = asString(record.name)
  const evidence = asString(record.evidence)
  const why = asString(record.why)
  const severity = asString(record.severity).toLowerCase()
  if (!name || !evidence || !why) {
    return { ok: false, reason: "A finding was missing a name, evidence quote, or reason." }
  }
  if (severity !== "high" && severity !== "medium" && severity !== "low") {
    return { ok: false, reason: `A finding had severity ${severity || "(empty)"}.` }
  }
  return {
    ok: true,
    finding: {
      name,
      location: asString(record.location),
      evidence,
      why,
      severity,
      action: asString(record.action) || "flag",
      diff: asString(record.diff),
    },
  }
}

function asString(value: unknown): string {
  return typeof value === "string" ? value : ""
}
