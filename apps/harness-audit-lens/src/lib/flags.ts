export type HarnessFlags = {
  reviewEveryToolCall: boolean
  relookupAfterRefundOrEscalation: boolean
  requireSpecialistForFacts: boolean
  maxTokens: number
}

export const DEFAULT_FLAGS: HarnessFlags = {
  reviewEveryToolCall: false,
  relookupAfterRefundOrEscalation: false,
  requireSpecialistForFacts: false,
  maxTokens: 220,
}

const LINE =
  /^\s*["']?(reviewEveryToolCall|relookupAfterRefundOrEscalation|requireSpecialistForFacts|maxTokens)["']?\s*[:=]\s*["']?(true|false|-?\d+(?:\.\d+)?)["']?,?\s*$/

export function readHarnessFlags(text: string): HarnessFlags {
  const flags: HarnessFlags = { ...DEFAULT_FLAGS }
  const trimmed = text.trim()
  if (trimmed.startsWith("{")) {
    try {
      const value = JSON.parse(trimmed) as unknown
      if (value && typeof value === "object" && !Array.isArray(value)) {
        applyRecord(flags, value as Record<string, unknown>)
        return flags
      }
    } catch {
      // Fall through to a line scan so a broken JSON paste still exposes the booleans.
    }
  }
  for (const line of text.split("\n")) {
    const match = line.match(LINE)
    if (!match?.[1] || match[2] === undefined) continue
    assign(flags, match[1], match[2])
  }
  return flags
}

export function agentMaxTokens(flags: HarnessFlags): number {
  const rounded = Math.round(flags.maxTokens)
  if (!Number.isFinite(rounded)) return DEFAULT_FLAGS.maxTokens
  return Math.min(220, Math.max(32, rounded))
}

function applyRecord(flags: HarnessFlags, value: Record<string, unknown>): void {
  for (const key of [
    "reviewEveryToolCall",
    "relookupAfterRefundOrEscalation",
    "requireSpecialistForFacts",
    "maxTokens",
  ] as const) {
    const raw = value[key]
    if (typeof raw === "boolean") assign(flags, key, raw ? "true" : "false")
    else if (typeof raw === "number" && Number.isFinite(raw)) assign(flags, key, String(raw))
    else if (typeof raw === "string" && /^(true|false|-?\d+(?:\.\d+)?)$/.test(raw)) assign(flags, key, raw)
  }
}

function assign(flags: HarnessFlags, key: string, raw: string): void {
  if (key === "maxTokens") {
    const value = Number(raw)
    if (Number.isFinite(value)) flags.maxTokens = value
    return
  }
  const on = raw === "true"
  if (key === "reviewEveryToolCall") flags.reviewEveryToolCall = on
  if (key === "relookupAfterRefundOrEscalation") flags.relookupAfterRefundOrEscalation = on
  if (key === "requireSpecialistForFacts") flags.requireSpecialistForFacts = on
}
