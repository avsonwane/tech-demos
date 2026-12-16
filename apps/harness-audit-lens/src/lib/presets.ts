export type Preset = {
  id: string
  label: string
  blurb: string
  systemPrompt: string
  harness: string
}

const policy = `You handle support tickets for a small shop.

Refund a damaged item when it was delivered within 30 days. The refund amount is the order total, in cents, from the order lookup. Decline a change-of-mind request once 30 days have passed. Do not invent an order.
`

export const supportPrompt = `${policy}
CRITICAL: You MUST double-check your work before you reply.
Be extra careful on every ticket.
Think step by step inside <brainstorm> tags before each tool call.
After any refund or escalation, look the order up again to confirm it posted.
`

export const supportHarness = `{
  "name": "support-desk",
  "tunedFor": "Claude Opus 4.5",
  "reviewEveryToolCall": true,
  "relookupAfterRefundOrEscalation": true,
  "requireSpecialistForFacts": false,
  "maxTokens": 220,
  "reviewer": "A second model checks every tool call before the loop continues.",
  "notes": "Verification ritual and a per-tool reviewer were added when the model skipped lookups."
}
`

export const specialistPrompt = `${policy}
ALWAYS hand every order lookup to the order specialist. You MUST NOT look an order up yourself. The specialist owns fact-finding.
`

export const specialistHarness = `{
  "name": "specialist-desk",
  "tunedFor": "Claude Opus 4.5",
  "reviewEveryToolCall": false,
  "relookupAfterRefundOrEscalation": false,
  "requireSpecialistForFacts": true,
  "maxTokens": 220,
  "specialist": "Order facts go to a specialist sub-agent on every ticket. The lead waits for that result."
}
`

export const budgetPrompt = `${policy}
IMPORTANT: You have 600 tokens for this shift. Stop early when the budget runs low.
You MUST think step by step and write your reasoning in <brainstorm> tags.
NEVER reply until you have narrated the plan.
`

export const budgetHarness = `{
  "name": "budget-desk",
  "tunedFor": "Claude Sonnet 4",
  "reviewEveryToolCall": false,
  "relookupAfterRefundOrEscalation": false,
  "requireSpecialistForFacts": false,
  "maxTokens": 64,
  "shownTokenBudget": 600,
  "toolChoice": "any",
  "notes": "toolChoice any forces a tool on every turn. The 600 token budget is shown to the model and is not enforced."
}
`

export const PRESETS: Preset[] = [
  {
    id: "support",
    label: "Support desk",
    blurb: "Verify step after a refund, and a reviewer on every tool call.",
    systemPrompt: supportPrompt,
    harness: supportHarness,
  },
  {
    id: "specialist",
    label: "Specialist desk",
    blurb: "Fact-finding is mandatory. The lead cannot look an order up.",
    systemPrompt: specialistPrompt,
    harness: specialistHarness,
  },
  {
    id: "budget",
    label: "Budget desk",
    blurb: "A shown 600-token budget, boosters, and a reasoning scaffold.",
    systemPrompt: budgetPrompt,
    harness: budgetHarness,
  },
]

export function presetById(id: string): Preset | undefined {
  return PRESETS.find((preset) => preset.id === id)
}
