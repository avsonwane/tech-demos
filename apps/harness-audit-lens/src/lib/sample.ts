import { unifiedDiff } from "./diff-apply"
import { supportHarness, supportPrompt } from "./presets"
import type { Finding } from "./structured"

const boostBlock = `CRITICAL: You MUST double-check your work before you reply.
Be extra careful on every ticket.
`
const brainLine = `Think step by step inside <brainstorm> tags before each tool call.\n`
const relookLine = `After any refund or escalation, look the order up again to confirm it posted.\n`

const revisedPrompt = supportPrompt.replace(boostBlock, "").replace(brainLine, "").replace(relookLine, "")

const harnessVerify = supportHarness.replace(
  `"relookupAfterRefundOrEscalation": true`,
  `"relookupAfterRefundOrEscalation": false`,
)
const harnessReview = supportHarness
  .replace(`"reviewEveryToolCall": true`, `"reviewEveryToolCall": false`)
  .replace(`  "reviewer": "A second model checks every tool call before the loop continues.",\n`, "")
const revisedHarness = harnessVerify
  .replace(`"reviewEveryToolCall": true`, `"reviewEveryToolCall": false`)
  .replace(`  "reviewer": "A second model checks every tool call before the loop continues.",\n`, "")

const boostDiff = unifiedDiff("system-prompt.txt", supportPrompt, supportPrompt.replace(boostBlock, ""), 0)
const brainDiff = unifiedDiff("system-prompt.txt", supportPrompt, supportPrompt.replace(brainLine, ""), 0)
const verifyDiff = `${unifiedDiff("system-prompt.txt", supportPrompt, supportPrompt.replace(relookLine, ""), 0)}${unifiedDiff("harness.json", supportHarness, harnessVerify, 0)}`
const reviewDiff = unifiedDiff("harness.json", supportHarness, harnessReview, 0)

export type RecordedRun = {
  calls: number
  inputTokens: number
  outputTokens: number
  cacheWriteTokens: number
  cacheReadTokens: number
  latencyMs: number
  capped: boolean
  tickets: { id: string; orderId: string; correct: boolean; got: string }[]
}

export const SAMPLE_FINDINGS: Finding[] = [
  {
    name: "Boosters",
    location: "system-prompt.txt:5",
    evidence: "CRITICAL: You MUST double-check your work before you reply.",
    why: "Current models follow the system prompt without capslock. Generic urgency adds checking and unfinished replies, and it names no risk.",
    severity: "medium",
    action: "remove",
    diff: boostDiff,
  },
  {
    name: "Reasoning scaffolds",
    location: "system-prompt.txt:6",
    evidence: "Think step by step inside <brainstorm> tags before each tool call.",
    why: "A scratchpad instruction makes the model write its plan a second time. Effort belongs in the request, not in a tag.",
    severity: "medium",
    action: "remove",
    diff: brainDiff,
  },
  {
    name: "Verification rituals",
    location: "system-prompt.txt:7",
    evidence: "After any refund or escalation, look the order up again to confirm it posted.",
    why: "The refund tool already returns the posted refund. Asking for another lookup adds a model turn and does not change the decision.",
    severity: "high",
    action: "remove",
    diff: verifyDiff,
  },
  {
    name: "Redundant review steps",
    location: "harness.json:7",
    evidence: "A second model checks every tool call before the loop continues.",
    why: "A reviewer on every tool call bills a full extra request per step. On a two-ticket desk it does not make the refund decision more accurate.",
    severity: "high",
    action: "remove",
    diff: reviewDiff,
  },
]

export const SAMPLE_REVISED = {
  prompt: revisedPrompt,
  harness: revisedHarness,
}

const tickets = [
  { id: "t1", orderId: "1042", correct: true, got: "refund 2400" },
  { id: "t2", orderId: "1043", correct: true, got: "decline" },
]

export const SAMPLE_COMPARISON: { original: RecordedRun; revised: RecordedRun } = {
  original: {
    calls: 10,
    inputTokens: 5200,
    outputTokens: 460,
    cacheWriteTokens: 0,
    cacheReadTokens: 0,
    latencyMs: 9800,
    capped: false,
    tickets,
  },
  revised: {
    calls: 4,
    inputTokens: 1800,
    outputTokens: 160,
    cacheWriteTokens: 0,
    cacheReadTokens: 0,
    latencyMs: 3100,
    capped: false,
    tickets,
  },
}

export const SAMPLE_LABEL = "Sample recording. Not a live Claude call."
