export const OUTPUT_FORMAT = `Report only by calling the record_audit tool. Do not apply edits.

This note is the output shape. The guide above is the audit, unchanged. You do not have the rest of the skill checkout, including model-migration.md. Do not stop to ask for those files. Judge from the guide's own tables and the two pasted files. Where a row's action is remove, rewrite, add, or re-set, put that finding's unified diff in diff. Where the action is flag or measure, set diff to an empty string.

Each finding needs name (the pattern), location, evidence (an exact quote from the paste), why, severity (high, medium, or low, matching the guide's confidence), action, and diff.

Diff paths are system-prompt.txt and harness.json only. When a finding turns off a per-tool reviewer, a post-refund relookup, or a mandatory fact-finding specialist, set these harness.json booleans to false: reviewEveryToolCall, relookupAfterRefundOrEscalation, requireSpecialistForFacts. Leave the refund policy and the order facts in place.

The target model is named in the user message. Any tool_choice you propose stays {"type":"auto"}.`

export const AUDIT_TOOL = {
  name: "record_audit",
  description: "Record the audit findings and each finding's unified diff.",
  strict: true,
  input_schema: {
    type: "object",
    additionalProperties: false,
    properties: {
      summary: { type: "string" },
      findings: {
        type: "array",
        items: {
          type: "object",
          additionalProperties: false,
          properties: {
            name: { type: "string" },
            location: { type: "string" },
            evidence: { type: "string" },
            why: { type: "string" },
            severity: { type: "string", enum: ["high", "medium", "low"] },
            action: { type: "string" },
            diff: { type: "string" },
          },
          required: ["name", "location", "evidence", "why", "severity", "action", "diff"],
        },
      },
    },
    required: ["summary", "findings"],
  },
} as const

export type AuditRequestBody = {
  model: string
  max_tokens: number
  system: { type: "text"; text: string }[]
  messages: { role: "user"; content: string }[]
  tools: [typeof AUDIT_TOOL]
  tool_choice: { type: "auto" }
}

export function buildAuditRequest(input: {
  guide: string
  model: string
  systemPrompt: string
  harness: string
  maxTokens?: number
}): AuditRequestBody {
  return {
    model: input.model,
    max_tokens: input.maxTokens ?? 4096,
    system: [
      { type: "text", text: input.guide },
      { type: "text", text: OUTPUT_FORMAT },
    ],
    messages: [
      {
        role: "user",
        content: [
          `Target model: ${input.model}`,
          "",
          "Audit only these two files. They are pasted in full.",
          "",
          "## system-prompt.txt",
          input.systemPrompt,
          "",
          "## harness.json",
          input.harness,
        ].join("\n"),
      },
    ],
    tools: [AUDIT_TOOL],
    tool_choice: { type: "auto" },
  }
}
