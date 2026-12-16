import { describe, expect, test } from "bun:test"
import { runStructuredAudit } from "./run-audit"
import {
  decideParse,
  extractAnthropicError,
  parseAuditReport,
  redactSecrets,
  type ContentBlock,
} from "./structured"

const finding = {
  name: "Boosters",
  location: "system-prompt.txt:1",
  evidence: "CRITICAL",
  why: "Emphasis over-triggers.",
  severity: "medium",
  action: "remove",
  diff: "",
}

describe("structured audit output", () => {
  test("reads a tool call", () => {
    const decision = decideParse(
      [{ type: "tool_use", name: "record_audit", input: { summary: "Two findings.", findings: [finding] } }],
      false,
    )
    expect(decision.action).toBe("accept")
    if (decision.action === "accept") expect(decision.report.findings[0]?.name).toBe("Boosters")
  })

  test("strips a json fence", () => {
    const fenced = "```json\n" + JSON.stringify({ summary: "ok", findings: [finding] }) + "\n```"
    const parsed = parseAuditReport(fenced)
    expect(parsed.ok).toBe(true)
  })

  test("asks for one repair, then fails", () => {
    const junk: ContentBlock[] = [{ type: "text", text: "I would flag a few things." }]
    expect(decideParse(junk, false).action).toBe("repair")
    const failed = decideParse(junk, true)
    expect(failed.action).toBe("fail")
    if (failed.action === "fail") expect(failed.error.type).toBe("invalid_audit_output")
  })

  test("the repair runner calls the model once more and then stops", async () => {
    const bodies: Record<string, unknown>[] = []
    const complete = async (body: Record<string, unknown>) => {
      bodies.push(body)
      if (bodies.length === 1) return { ok: true as const, content: [{ type: "text", text: "not json" }] }
      return {
        ok: true as const,
        content: [
          {
            type: "tool_use",
            name: "record_audit",
            id: "toolu_1",
            input: { summary: "fixed", findings: [finding] },
          },
        ],
      }
    }
    const result = await runStructuredAudit({
      guide: "GUIDE",
      model: "claude-sonnet-4-5",
      systemPrompt: "prompt",
      harness: "{}",
      complete,
    })
    expect(bodies).toHaveLength(2)
    expect(result.ok).toBe(true)

    const alwaysBad = await runStructuredAudit({
      guide: "GUIDE",
      model: "claude-sonnet-4-5",
      systemPrompt: "prompt",
      harness: "{}",
      complete: async () => ({ ok: true as const, content: [{ type: "text", text: "nope" }] }),
    })
    expect(alwaysBad.ok).toBe(false)
    if (!alwaysBad.ok) expect(alwaysBad.error.type).toBe("invalid_audit_output")
  })

  test("an API error is not retried", async () => {
    let calls = 0
    const result = await runStructuredAudit({
      guide: "GUIDE",
      model: "claude-sonnet-4-5",
      systemPrompt: "prompt",
      harness: "{}",
      complete: async () => {
        calls += 1
        return { ok: false as const, error: { type: "authentication_error", message: "bad key" } }
      },
    })
    expect(calls).toBe(1)
    expect(result).toEqual({ ok: false, error: { type: "authentication_error", message: "bad key" } })
  })

  test("surfaces Anthropic error.type and error.message", () => {
    const error = extractAnthropicError(400, {
      type: "error",
      error: { type: "invalid_request_error", message: "tools.0.strict is not supported" },
    })
    expect(error).toEqual({
      type: "invalid_request_error",
      message: "tools.0.strict is not supported",
    })
  })

  test("redacts a key that leaked into an error", () => {
    const secret = "sk-ant-api03-secret-value"
    expect(redactSecrets(`rejected ${secret}`, secret)).toBe("rejected [redacted]")
  })
})
