import { buildAuditRequest, type AuditRequestBody } from "./audit-prompt"
import {
  decideParse,
  type AnthropicError,
  type AuditReport,
  type ContentBlock,
} from "./structured"

export const REPAIR_TEXT = "Call the record_audit tool with the audit report. Do not use a markdown fence."

export type Complete = (
  body: Record<string, unknown>,
) => Promise<{ ok: true; content: ContentBlock[] } | { ok: false; error: AnthropicError }>

export async function runStructuredAudit(input: {
  guide: string
  model: string
  systemPrompt: string
  harness: string
  complete: Complete
}): Promise<{ ok: true; report: AuditReport } | { ok: false; error: AnthropicError }> {
  const request = buildAuditRequest(input)
  const first = await input.complete(asBody(request))
  if (!first.ok) return first
  const decision = decideParse(first.content, false)
  if (decision.action === "accept") return { ok: true, report: decision.report }
  if (decision.action === "fail") return { ok: false, error: decision.error }
  const second = await input.complete(repairBody(request, first.content))
  if (!second.ok) return second
  const again = decideParse(second.content, true)
  if (again.action === "accept") return { ok: true, report: again.report }
  if (again.action === "fail") return { ok: false, error: again.error }
  return {
    ok: false,
    error: { type: "invalid_audit_output", message: "The audit reply could not be parsed." },
  }
}

function repairBody(request: AuditRequestBody, content: ContentBlock[]): Record<string, unknown> {
  const tool = content.find((block) => block.type === "tool_use" && block.name === "record_audit" && block.id)
  const assistant = content.length > 0 ? content : [{ type: "text", text: "(empty)" }]
  const user = tool
    ? {
        role: "user",
        content: [
          {
            type: "tool_result",
            tool_use_id: tool.id,
            is_error: true,
            content: REPAIR_TEXT,
          },
        ],
      }
    : { role: "user", content: REPAIR_TEXT }
  return {
    ...request,
    messages: [...request.messages, { role: "assistant", content: assistant }, user],
  }
}

function asBody(request: AuditRequestBody): Record<string, unknown> {
  return request as unknown as Record<string, unknown>
}
