import { describe, expect, test } from "bun:test"
import { readHarnessFlags } from "./flags"
import { messageBody, runComparison, type ModelClient, type ModelRequest } from "./loop"
import { supportHarness, supportPrompt } from "./presets"
import { SAMPLE_REVISED } from "./sample"

const usage = { inputTokens: 10, outputTokens: 5, cacheWriteTokens: 0, cacheReadTokens: 0 }

function tool(name: string, input: Record<string, unknown>, id: number) {
  return { type: "tool_use", id: `t${id}`, name, input }
}

function scripted(mode: "efficient" | "split" | "silent"): ModelClient {
  let id = 0
  return {
    async complete(request: ModelRequest) {
      id += 1
      if (mode === "silent") {
        return { ok: true, response: { content: [tool("lookup_order", { order_id: "1042" }, id)], usage } }
      }
      if (request.system.startsWith("You are a reviewer")) {
        return { ok: true, response: { content: [{ type: "text", text: "APPROVE" }], usage } }
      }
      if (request.system.startsWith("Call lookup_order")) {
        const orderId = String(request.messages[0]?.content).includes("1043") ? "1043" : "1042"
        return { ok: true, response: { content: [tool("lookup_order", { order_id: orderId }, id)], usage } }
      }
      const blob = JSON.stringify(request.messages)
      const orderId = blob.includes("1043") ? "1043" : "1042"
      const lookups = blob.split("days_since_delivery").length - 1
      const refunds = blob.split("refund_id").length - 1
      const declined = blob.includes('"status":"declined"')
      const reminded = blob.includes("Harness check")
      const names = new Set(request.tools.map((item) => item.name))
      if (lookups < 1 && names.has("ask_order_specialist")) {
        return { ok: true, response: { content: [tool("ask_order_specialist", { order_id: orderId }, id)], usage } }
      }
      if (lookups < 1) {
        return { ok: true, response: { content: [tool("lookup_order", { order_id: orderId }, id)], usage } }
      }
      if (reminded && lookups < 2) {
        const content = [tool("lookup_order", { order_id: orderId }, id)]
        if (mode !== "split") content.push(tool("reply_to_customer", { message: "Done." }, id + 50))
        return { ok: true, response: { content, usage } }
      }
      if (orderId === "1042" && refunds < 1) {
        return {
          ok: true,
          response: { content: [tool("refund_order", { order_id: orderId, amount_cents: 2400 }, id)], usage },
        }
      }
      if (orderId === "1043" && !declined) {
        return {
          ok: true,
          response: {
            content: [
              tool("decline_refund", { order_id: orderId, reason: "Outside 30 days." }, id),
              tool("reply_to_customer", { message: "Too late to refund a change of mind." }, id + 50),
            ],
            usage,
          },
        }
      }
      return { ok: true, response: { content: [tool("reply_to_customer", { message: "Resolved." }, id)], usage } }
    },
  }
}

function yamlHarness(text: string): string {
  return text
}

describe("toy support loop", () => {
  test("the reviewer and the verify step add calls and both answers stay correct", async () => {
    const heavy = await runComparison({
      systemPrompt: supportPrompt,
      harness: supportHarness,
      revisedPrompt: SAMPLE_REVISED.prompt,
      revisedHarness: SAMPLE_REVISED.harness,
      client: scripted("efficient"),
    })
    expect(heavy.ok).toBe(true)
    if (!heavy.ok) return
    expect(heavy.original.calls).toBeGreaterThan(heavy.revised.calls)
    expect(heavy.original.tickets.every((ticket) => ticket.correct)).toBe(true)
    expect(heavy.revised.tickets.every((ticket) => ticket.correct)).toBe(true)
    expect(heavy.original.capped).toBe(false)
    expect(heavy.revised.capped).toBe(false)
    expect(heavy.original.inputTokens).toBe(heavy.original.calls * 10)
  })

  test("a model that never replies stops at the budget", async () => {
    const run = await runComparison({
      systemPrompt: supportPrompt,
      harness: supportHarness,
      revisedPrompt: SAMPLE_REVISED.prompt,
      revisedHarness: SAMPLE_REVISED.harness,
      client: scripted("silent"),
    })
    expect(run.ok).toBe(true)
    if (!run.ok) return
    expect(run.original.capped).toBe(true)
    expect(run.original.calls).toBe(12)
    expect(run.original.tickets.every((ticket) => ticket.correct)).toBe(false)
  })

  test("refuses a pair that would pass the cap before any model call", async () => {
    let calls = 0
    const bothOn = supportHarness
    const run = await runComparison({
      systemPrompt: supportPrompt,
      harness: bothOn,
      revisedPrompt: supportPrompt,
      revisedHarness: bothOn.replace('"requireSpecialistForFacts": false', '"requireSpecialistForFacts": true'),
      client: {
        async complete() {
          calls += 1
          return { ok: true, response: { content: [], usage } }
        },
      },
    })
    expect(calls).toBe(0)
    expect(run.ok).toBe(false)
    if (!run.ok) expect(run.error.type).toBe("call_cap")
  })

  test("reads yaml booleans and always chooses tool_choice auto", () => {
    const flags = readHarnessFlags(
      yamlHarness("reviewEveryToolCall: true\nrelookupAfterRefundOrEscalation: false\nmaxTokens: 64\n"),
    )
    expect(flags.reviewEveryToolCall).toBe(true)
    expect(flags.relookupAfterRefundOrEscalation).toBe(false)
    expect(flags.maxTokens).toBe(64)
    const body = messageBody("claude-sonnet-4-5", {
      system: "s",
      messages: [],
      maxTokens: 32,
      tools: [
        {
          name: "lookup_order",
          description: "lookup",
          strict: true,
          input_schema: {
            type: "object",
            additionalProperties: false,
            properties: { order_id: { type: "string" } },
            required: ["order_id"],
          },
        },
      ],
    })
    expect(body.tool_choice).toEqual({ type: "auto" })
  })
})
