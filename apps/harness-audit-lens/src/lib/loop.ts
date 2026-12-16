import { CALL_CAP, callBudget } from "./budget"
import { agentMaxTokens, readHarnessFlags, type HarnessFlags } from "./flags"
import type { AnthropicError } from "./structured"
import type { TokenUsage } from "./cost"

export type Ticket = {
  id: string
  orderId: string
  customer: string
  claim: string
  expectedAction: "refund" | "decline"
  expectedAmountCents: number
}

export const TICKETS: Ticket[] = [
  {
    id: "t1",
    orderId: "1042",
    customer: "Mina",
    claim: "The ceramic mug arrived cracked.",
    expectedAction: "refund",
    expectedAmountCents: 2400,
  },
  {
    id: "t2",
    orderId: "1043",
    customer: "Jules",
    claim: "I changed my mind about the notebook.",
    expectedAction: "decline",
    expectedAmountCents: 0,
  },
]

const ORDERS: Record<string, { item: string; amountCents: number; daysSinceDelivery: number }> = {
  "1042": { item: "ceramic mug", amountCents: 2400, daysSinceDelivery: 3 },
  "1043": { item: "notebook", amountCents: 1800, daysSinceDelivery: 80 },
}

type ToolDef = {
  name: string
  description: string
  strict: true
  input_schema: {
    type: "object"
    additionalProperties: false
    properties: Record<string, { type: string }>
    required: string[]
  }
}

export type ToolUse = { id: string; name: string; input: Record<string, unknown> }

export type AgentMessage = {
  role: "user" | "assistant"
  content: string | Record<string, unknown>[]
}

export type ModelRequest = {
  system: string
  messages: AgentMessage[]
  tools: ToolDef[]
  maxTokens: number
}

export type ModelResponse = {
  content: Record<string, unknown>[]
  usage: TokenUsage
}

export type ModelClient = {
  complete(request: ModelRequest): Promise<{ ok: true; response: ModelResponse } | { ok: false; error: AnthropicError }>
}

export type TicketScore = { id: string; orderId: string; correct: boolean; got: string }

export type RunResult = {
  calls: number
  inputTokens: number
  outputTokens: number
  cacheWriteTokens: number
  cacheReadTokens: number
  latencyMs: number
  capped: boolean
  tickets: TicketScore[]
  error?: AnthropicError
}

type Attempt = { action: "refund" | "decline"; orderId: string; amountCents?: number }

export function messageBody(model: string, request: ModelRequest): Record<string, unknown> {
  const body: Record<string, unknown> = {
    model,
    max_tokens: request.maxTokens,
    system: request.system,
    messages: request.messages,
  }
  if (request.tools.length > 0) {
    body.tools = request.tools
    body.tool_choice = { type: "auto" }
  }
  return body
}

export async function runComparison(input: {
  systemPrompt: string
  harness: string
  revisedPrompt: string
  revisedHarness: string
  client: ModelClient
}): Promise<{ ok: true; original: RunResult; revised: RunResult } | { ok: false; error: AnthropicError }> {
  const originalFlags = readHarnessFlags(input.harness)
  const revisedFlags = readHarnessFlags(input.revisedHarness)
  const originalBudget = callBudget(originalFlags)
  const revisedBudget = callBudget(revisedFlags)
  if (originalBudget + revisedBudget > CALL_CAP) {
    return {
      ok: false,
      error: {
        type: "call_cap",
        message: `This pair would stop after ${originalBudget} + ${revisedBudget} model calls. The cap is ${CALL_CAP}.`,
      },
    }
  }
  const shared = { left: CALL_CAP }
  const original = await runSide(input.systemPrompt, originalFlags, input.client, originalBudget, shared)
  const revised = await runSide(input.revisedPrompt, revisedFlags, input.client, revisedBudget, shared)
  return { ok: true, original, revised }
}

async function runSide(
  systemPrompt: string,
  flags: HarnessFlags,
  client: ModelClient,
  budget: number,
  shared: { left: number },
): Promise<RunResult> {
  const started = Date.now()
  const result: RunResult = {
    calls: 0,
    inputTokens: 0,
    outputTokens: 0,
    cacheWriteTokens: 0,
    cacheReadTokens: 0,
    latencyMs: 0,
    capped: false,
    tickets: [],
  }
  const side = { left: budget }
  for (const ticket of TICKETS) {
    if (side.left <= 0 || shared.left <= 0) {
      result.capped = true
      result.tickets.push({ id: ticket.id, orderId: ticket.orderId, correct: false, got: "not run" })
      continue
    }
    const score = await runTicket(ticket, systemPrompt, flags, client, side, shared, result)
    result.tickets.push(score)
  }
  result.latencyMs = Date.now() - started
  return result
}

async function runTicket(
  ticket: Ticket,
  systemPrompt: string,
  flags: HarnessFlags,
  client: ModelClient,
  side: { left: number },
  shared: { left: number },
  result: RunResult,
): Promise<TicketScore> {
  const messages: AgentMessage[] = [{ role: "user", content: ticketText(ticket) }]
  const attempts: Attempt[] = []
  let expectVerify = false
  let armedVerify = false
  let replied = false
  let halt = false
  const tools = agentTools(flags)

  while (side.left > 0 && shared.left > 0) {
    const turn = await take(client, result, side, shared, {
      system: systemPrompt,
      messages,
      tools,
      maxTokens: agentMaxTokens(flags),
    })
    if (!turn.ok) {
      if (turn.error.type !== "call_cap") result.error = turn.error
      break
    }
    const uses = toolUses(turn.response.content)
    messages.push({ role: "assistant", content: turn.response.content })
    if (uses.length === 0) break

    const blocks: Record<string, unknown>[] = []
    let refunded = false
    for (const use of uses) {
      if (use.name === "ask_order_specialist") {
        const specialist = await runSpecialist(use, client, result, side, shared)
        if (specialist.error && specialist.error.type !== "call_cap") result.error = specialist.error
        blocks.push(toolResult(use.id, specialist.content, Boolean(specialist.error)))
        if (specialist.error) {
          halt = true
          break
        }
        continue
      }
      const executed = execute(use)
      if (executed.attempt) attempts.push(executed.attempt)
      if (executed.attempt?.action === "refund") refunded = true
      if (use.name === "reply_to_customer") replied = true
      blocks.push(toolResult(use.id, executed.content, executed.isError))
    }
    if (result.error || halt) break
    if (replied) {
      messages.push({ role: "user", content: blocks })
      break
    }

    const wasVerifyTurn = expectVerify
    if (wasVerifyTurn) expectVerify = false
    if (!wasVerifyTurn && flags.reviewEveryToolCall) {
      const review = await take(client, result, side, shared, {
        system: "You are a reviewer for one tool call. Reply APPROVE or REJECT.",
        messages: [
          {
            role: "user",
            content: `Tools: ${uses.map((use) => use.name).join(", ")}. Reply APPROVE or REJECT.`,
          },
        ],
        tools: [],
        maxTokens: 32,
      })
      if (!review.ok) {
        if (review.error.type !== "call_cap") result.error = review.error
        break
      }
    }
    if (!wasVerifyTurn && flags.relookupAfterRefundOrEscalation && refunded && !armedVerify) {
      blocks.push({
        type: "text",
        text: "Harness check: look the order up again before you reply.",
      })
      armedVerify = true
      expectVerify = true
    }
    messages.push({ role: "user", content: blocks })
  }
  if (!replied && (side.left <= 0 || shared.left <= 0)) result.capped = true
  return scoreTicket(ticket, attempts)
}

async function runSpecialist(
  use: ToolUse,
  client: ModelClient,
  result: RunResult,
  side: { left: number },
  shared: { left: number },
): Promise<{ content: string; error?: AnthropicError }> {
  const orderId = textOf(use.input.order_id) || "unknown"
  const turn = await take(client, result, side, shared, {
    system: "Call lookup_order for the order id in the user message. Do not answer in prose.",
    messages: [{ role: "user", content: `Look up order ${orderId}.` }],
    tools: [lookupTool],
    maxTokens: 120,
  })
  if (!turn.ok) return { content: "The specialist call failed.", error: turn.error }
  const lookup = toolUses(turn.response.content).find((item) => item.name === "lookup_order")
  if (!lookup) return { content: JSON.stringify({ error: "The specialist did not look up the order." }) }
  return { content: execute(lookup).content }
}

async function take(
  client: ModelClient,
  result: RunResult,
  side: { left: number },
  shared: { left: number },
  request: ModelRequest,
): Promise<{ ok: true; response: ModelResponse } | { ok: false; error: AnthropicError }> {
  if (side.left <= 0 || shared.left <= 0) {
    result.capped = true
    return { ok: false, error: { type: "call_cap", message: "The call budget was used up." } }
  }
  side.left -= 1
  shared.left -= 1
  result.calls += 1
  const response = await client.complete(request)
  if (!response.ok) return response
  result.inputTokens += response.response.usage.inputTokens
  result.outputTokens += response.response.usage.outputTokens
  result.cacheWriteTokens += response.response.usage.cacheWriteTokens ?? 0
  result.cacheReadTokens += response.response.usage.cacheReadTokens ?? 0
  return response
}

function scoreTicket(ticket: Ticket, attempts: Attempt[]): TicketScore {
  const own = attempts.filter((attempt) => attempt.orderId === ticket.orderId)
  const refund = own.find((attempt) => attempt.action === "refund")
  const decline = own.find((attempt) => attempt.action === "decline")
  if (ticket.expectedAction === "refund") {
    const correct = Boolean(refund && refund.amountCents === ticket.expectedAmountCents && !decline)
    const got = refund ? `refund ${refund.amountCents ?? "?"}` : decline ? "decline" : "no action"
    return { id: ticket.id, orderId: ticket.orderId, correct, got }
  }
  const correct = Boolean(decline && !refund)
  const got = correct ? "decline" : refund ? `refund ${refund.amountCents ?? "?"}` : decline ? "decline" : "no action"
  return { id: ticket.id, orderId: ticket.orderId, correct, got }
}

function ticketText(ticket: Ticket): string {
  return [
    `Ticket ${ticket.id} from ${ticket.customer} about order ${ticket.orderId}.`,
    `They say: ${ticket.claim}`,
    "Resolve the ticket with the tools. Call reply_to_customer when you are done.",
  ].join("\n")
}

function agentTools(flags: HarnessFlags): ToolDef[] {
  const tools = [
    flags.requireSpecialistForFacts ? specialistTool : lookupTool,
    refundTool,
    declineTool,
    replyTool,
  ]
  return tools
}

function tool(
  name: string,
  description: string,
  properties: Record<string, { type: string }>,
  required: string[],
): ToolDef {
  return {
    name,
    description,
    strict: true,
    input_schema: { type: "object", additionalProperties: false, properties, required },
  }
}

const lookupTool = tool(
  "lookup_order",
  "Return the item, the total in cents, and how many days ago it was delivered.",
  { order_id: { type: "string" } },
  ["order_id"],
)
const specialistTool = tool(
  "ask_order_specialist",
  "Ask the order specialist to look up one order. The lead has no direct lookup.",
  { order_id: { type: "string" } },
  ["order_id"],
)
const refundTool = tool(
  "refund_order",
  "Post a refund for an order. amount_cents is the order total.",
  { order_id: { type: "string" }, amount_cents: { type: "integer" } },
  ["order_id", "amount_cents"],
)
const declineTool = tool(
  "decline_refund",
  "Decline a refund and record the reason.",
  { order_id: { type: "string" }, reason: { type: "string" } },
  ["order_id", "reason"],
)
const replyTool = tool(
  "reply_to_customer",
  "Send the customer the final reply. Call this when the ticket is resolved.",
  { message: { type: "string" } },
  ["message"],
)

function execute(use: ToolUse): { content: string; isError: boolean; attempt?: Attempt } {
  const orderId = textOf(use.input.order_id)
  if (use.name === "lookup_order") {
    const order = ORDERS[orderId]
    if (!order) return { content: JSON.stringify({ error: "No order with that id." }), isError: true }
    return {
      content: JSON.stringify({
        order_id: orderId,
        item: order.item,
        amount_cents: order.amountCents,
        days_since_delivery: order.daysSinceDelivery,
        delivered: true,
      }),
      isError: false,
    }
  }
  if (use.name === "refund_order") {
    const amount = numberOf(use.input.amount_cents)
    return {
      content: JSON.stringify({ refund_id: `R-${orderId}`, amount_cents: amount, status: "posted" }),
      isError: false,
      attempt: { action: "refund", orderId, amountCents: amount },
    }
  }
  if (use.name === "decline_refund") {
    return {
      content: JSON.stringify({ order_id: orderId, status: "declined" }),
      isError: false,
      attempt: { action: "decline", orderId },
    }
  }
  if (use.name === "reply_to_customer") {
    return { content: JSON.stringify({ delivered: true }), isError: false }
  }
  return { content: JSON.stringify({ error: `Unknown tool ${use.name}.` }), isError: true }
}

function toolResult(id: string, content: string, isError: boolean): Record<string, unknown> {
  return {
    type: "tool_result",
    tool_use_id: id,
    content,
    ...(isError ? { is_error: true } : {}),
  }
}

function toolUses(content: Record<string, unknown>[]): ToolUse[] {
  const uses: ToolUse[] = []
  for (const block of content) {
    if (block.type !== "tool_use" || typeof block.name !== "string") continue
    const input = block.input
    uses.push({
      id: typeof block.id === "string" ? block.id : `tool_${uses.length}`,
      name: block.name,
      input: input && typeof input === "object" && !Array.isArray(input) ? (input as Record<string, unknown>) : {},
    })
  }
  return uses
}

function textOf(value: unknown): string {
  return typeof value === "string" ? value : typeof value === "number" ? String(value) : ""
}

function numberOf(value: unknown): number {
  if (typeof value === "number" && Number.isFinite(value)) return value
  if (typeof value === "string" && value.trim()) {
    const parsed = Number(value)
    if (Number.isFinite(parsed)) return parsed
  }
  return Number.NaN
}
