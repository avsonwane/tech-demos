import type { AttemptResult } from "./parse.ts"
import type { SkillMapUpdate } from "./types.ts"

export type ResolvedTurn = {
  update: SkillMapUpdate | null
  message: string
  repaired: boolean
  warning: string | null
  callFailed: boolean
}

function looksLikeJson(text: string): boolean {
  const trimmed = text.trim()
  return trimmed.startsWith("{") || trimmed.startsWith("```")
}

export function visibleMessage(result: AttemptResult): string {
  const text = result.fallbackText.trim()
  const structured = result.update?.message.trim() ?? ""
  if (text && !looksLikeJson(text)) return text
  if (structured) return structured
  return text
}

export async function resolveStructured(
  attempt: (repair: { reason: string; fallbackText: string } | null) => Promise<AttemptResult>,
): Promise<ResolvedTurn> {
  let first: AttemptResult
  try {
    first = await attempt(null)
  } catch (error) {
    const message = error instanceof Error ? error.message : "The model call failed."
    return { update: null, message, repaired: false, warning: message, callFailed: true }
  }
  if (first.ok && first.update) {
    return { update: first.update, message: visibleMessage(first), repaired: false, warning: null, callFailed: false }
  }

  let second: AttemptResult
  try {
    second = await attempt({ reason: first.reason ?? "invalid skill map", fallbackText: first.fallbackText })
  } catch (error) {
    const message = error instanceof Error ? error.message : "The model call failed."
    return {
      update: null,
      message: first.fallbackText.trim() || message,
      repaired: true,
      warning: first.reason ?? message,
      callFailed: false,
    }
  }
  if (second.ok && second.update) {
    return { update: second.update, message: visibleMessage(second), repaired: true, warning: null, callFailed: false }
  }
  const message =
    visibleMessage(second) ||
    first.fallbackText.trim() ||
    "I could not read the skill map. The lesson can continue, and the panel is unchanged."
  return {
    update: null,
    message,
    repaired: true,
    warning: second.reason ?? first.reason,
    callFailed: false,
  }
}
