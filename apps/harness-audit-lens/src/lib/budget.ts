import type { HarnessFlags } from "./flags"

export const TICKET_COUNT = 2
export const CALL_CAP = 20

/**
 * Hard stop for one side, and the number the page shows before a live run.
 * Two tickets, each allowed a lookup, an action, and a reply, plus the extra
 * model calls the booleans add (reviewer, verify lookup, specialist).
 */
export function callBudget(flags: HarnessFlags, tickets = TICKET_COUNT): number {
  let per = 3
  if (flags.reviewEveryToolCall) per += 2
  if (flags.relookupAfterRefundOrEscalation) per += 1
  if (flags.requireSpecialistForFacts) per += 1
  return per * tickets
}

export function pairBudget(original: HarnessFlags, revised: HarnessFlags): {
  original: number
  revised: number
  total: number
  cap: number
  ok: boolean
} {
  const originalCalls = callBudget(original)
  const revisedCalls = callBudget(revised)
  const total = originalCalls + revisedCalls
  return { original: originalCalls, revised: revisedCalls, total, cap: CALL_CAP, ok: total <= CALL_CAP }
}
