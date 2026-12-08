import { describe, expect, test } from "bun:test"

import {
  anthropicRepair,
  geminiRepair,
  interpretAnthropic,
  interpretGemini,
  parseModelText,
  parseUpdate,
} from "../src/features/tutor/parse.ts"
import { repairNote } from "../src/features/tutor/prompt.ts"
import { redact } from "../src/features/tutor/redact.ts"
import { resolveStructured, visibleMessage } from "../src/features/tutor/resolve.ts"
import type { SkillMapUpdate } from "../src/features/tutor/types.ts"

function payload(overrides: Record<string, unknown> = {}) {
  return {
    message: "What does delta measure?",
    skills: [{ id: "delta", name: "Delta", score: 2, focus: true }],
    phase: "diagnostic",
    review_due: false,
    review_note: "",
    final_test: { active: false, score: -1, summary: "" },
    ...overrides,
  }
}

describe("parse", () => {
  test("reads a tool payload and ignores extra keys", () => {
    const parsed = parseUpdate({ ...payload(), extra: "ignore me" })
    expect(parsed.ok).toBe(true)
    if (!parsed.ok) return
    expect(parsed.update.message).toBe("What does delta measure?")
    expect(parsed.update.skills[0]).toEqual({ id: "delta", name: "Delta", score: 2, focus: true })
    expect(parsed.update.finalTest).toBeNull()
    expect(parsed.update.phase).toBe("diagnostic")
  })

  test("rejects scores outside 0-5 and empty messages", () => {
    expect(parseUpdate(payload({ skills: [{ id: "delta", name: "Delta", score: 6, focus: false }] })).ok).toBe(false)
    expect(parseUpdate(payload({ skills: [{ id: "delta", name: "Delta", score: 2.5, focus: false }] })).ok).toBe(false)
    expect(parseUpdate(payload({ message: "  " })).ok).toBe(false)
  })

  test("keeps a mastery score and drops an inactive quiz", () => {
    const scored = parseUpdate(payload({ final_test: { active: true, score: 60, summary: "Rho is open." } }))
    expect(scored.ok).toBe(true)
    if (!scored.ok) return
    expect(scored.update.finalTest).toEqual({ score: 60, summary: "Rho is open." })
    const inactive = parseUpdate(payload())
    expect(inactive.ok).toBe(true)
    if (!inactive.ok) return
    expect(inactive.update.finalTest).toBeNull()
  })

  test("parses fenced Gemini JSON and reports broken JSON", () => {
    const fenced = "```json\n" + JSON.stringify(payload()) + "\n```"
    const parsed = parseModelText(fenced)
    expect(parsed.ok).toBe(true)
    expect(parseModelText("not json").ok).toBe(false)
  })

  test("reads an Anthropic tool call and keeps text when the tool is missing", () => {
    const hit = interpretAnthropic({
      stop_reason: "tool_use",
      content: [
        { type: "text", text: "When the stock rises, what happens to a call?" },
        { type: "tool_use", id: "toolu_1", name: "record_skill_map", input: payload() },
      ],
    })
    expect(hit.ok).toBe(true)
    expect(hit.fallbackText).toContain("what happens to a call")
    expect(hit.toolUseIds).toEqual(["toolu_1"])
    expect(visibleMessage(hit)).toBe("When the stock rises, what happens to a call?")

    const miss = interpretAnthropic({
      stop_reason: "end_turn",
      content: [{ type: "text", text: "What is gamma?" }],
    })
    expect(miss.ok).toBe(false)
    expect(miss.reason).toBe("record_skill_map was not called")
    expect(miss.fallbackText).toBe("What is gamma?")
  })

  test("reads Gemini JSON and a repair note names the failure", () => {
    const raw = JSON.stringify(payload({ review_due: true, review_note: "Back to delta." }))
    const hit = interpretGemini({
      candidates: [{ content: { parts: [{ text: raw }] }, finishReason: "STOP" }],
    })
    expect(hit.ok).toBe(true)
    expect(hit.update?.reviewDue).toBe(true)
    expect(visibleMessage(hit)).toBe("What does delta measure?")
    expect(repairNote("a skill score was outside 0-5")).toContain("a skill score was outside 0-5")
    expect(repairNote("x")).toContain("APP NOTE (repair")
  })

  test("repair pairs a tool_result with tool_use and otherwise sends a user note", () => {
    const base = [{ role: "user" as const, content: "Teach me." }]
    const withTool = anthropicRepair(
      base,
      { content: [{ type: "tool_use", id: "toolu_9", name: "record_skill_map", input: { message: "" } }] },
      "message was empty",
    )
    const user = withTool[2]
    expect(withTool[1]?.role).toBe("assistant")
    const content = user?.content
    expect(Array.isArray(content)).toBe(true)
    if (!Array.isArray(content)) return
    const result = content[0] as { type: string; is_error: boolean; tool_use_id: string }
    expect(result.type).toBe("tool_result")
    expect(result.is_error).toBe(true)
    expect(result.tool_use_id).toBe("toolu_9")

    const prose = anthropicRepair(base, { content: [{ type: "text", text: "What is delta?" }] }, "record_skill_map was not called")
    const proseNote = typeof prose[2]?.content === "string" ? prose[2].content : ""
    expect(proseNote).toContain("record_skill_map was not called")

    const gemini = geminiRepair([{ role: "user", parts: [{ text: "Teach me." }] }], "{", "invalid JSON")
    expect(gemini[1]?.role).toBe("model")
    const repairText = gemini[2]?.parts?.[0]?.text ?? ""
    expect(repairText).toContain("invalid JSON")
  })

  test("retries a bad payload once and does not throw when both attempts fail", async () => {
    const update = parseUpdate(payload())
    expect(update.ok).toBe(true)
    if (!update.ok) return
    let calls = 0
    const repaired = await resolveStructured(async (repair) => {
      calls += 1
      if (!repair) return { ok: false, update: null, fallbackText: "What is delta?", reason: "record_skill_map was not called" }
      return { ok: true, update: update.update, fallbackText: "", reason: null }
    })
    expect(calls).toBe(2)
    expect(repaired.repaired).toBe(true)
    expect(repaired.update?.skills[0]?.score).toBe(2)
    expect(repaired.message).toBe("What does delta measure?")

    calls = 0
    const failed = await resolveStructured(async () => {
      calls += 1
      return { ok: false, update: null, fallbackText: "Ask about theta.", reason: "no JSON object" }
    })
    expect(calls).toBe(2)
    expect(failed.update).toBeNull()
    expect(failed.message).toBe("Ask about theta.")
    expect(failed.warning).toBe("no JSON object")

    const thrown = await resolveStructured(async () => {
      throw new Error("The model returned HTTP 401.")
    })
    expect(thrown.update).toBeNull()
    expect(thrown.repaired).toBe(false)
    expect(thrown.message).toContain("HTTP 401")
  })

  test("redacts a key that leaks into an error string", () => {
    const key = "sk-ant-api-secret-value"
    expect(redact(`rejected ${key} at the edge`, [key])).toBe("rejected [redacted] at the edge")
    expect(redact("short", ["abc"])).toBe("short")
  })
})

describe("visible message", () => {
  test("prefers prose over a JSON blob", () => {
    const update: SkillMapUpdate = {
      message: "Which greek is theta?",
      skills: [],
      phase: "tutoring",
      reviewDue: false,
      reviewNote: "",
      finalTest: null,
    }
    expect(visibleMessage({ ok: true, update, fallbackText: "Which greek is theta?", reason: null })).toBe(
      "Which greek is theta?",
    )
    expect(visibleMessage({ ok: true, update, fallbackText: "{\"message\":\"hidden\"}", reason: null })).toBe(
      "Which greek is theta?",
    )
  })
})
