import { createHash } from "node:crypto"
import { readFileSync } from "node:fs"
import { describe, expect, test } from "bun:test"

import { EXTRA_ACK, extraMessage, skillFilePath, systemPrompt } from "../src/features/tutor/prompt.ts"
import { buildAnthropicRequest, buildGeminiRequest } from "../src/features/tutor/providers.ts"

const SKILL_SHA256 = "9190b68440ad99be4d865c63b87939f23a362efac0776c5a67c93d1498bb5e37"

describe("system prompt", () => {
  test("equals the vendored SKILL.md byte for byte", () => {
    const file = readFileSync(skillFilePath())
    const prompt = systemPrompt()
    expect(prompt).toBe(file.toString("utf8"))
    expect(Buffer.from(prompt, "utf8").equals(file)).toBe(true)
    expect(createHash("sha256").update(file).digest("hex")).toBe(SKILL_SHA256)
    expect(prompt.startsWith('---\nname: "socratic-tutor"')).toBe(true)
    expect(prompt.includes("APP NOTE")).toBe(false)
  })

  test("keeps the app note out of the system prompt and out of the ack", () => {
    const anthropic = extraMessage("anthropic")
    const gemini = extraMessage("gemini")
    expect(anthropic.startsWith("APP NOTE (not part of the Socratic Tutor skill):")).toBe(true)
    expect(gemini.startsWith("APP NOTE (not part of the Socratic Tutor skill):")).toBe(true)
    expect(anthropic).not.toBe(systemPrompt())
    expect(gemini).toContain("Reply with only the JSON object")
    expect(anthropic).toContain("record_skill_map")
    expect(EXTRA_ACK.includes("APP NOTE")).toBe(false)
    expect(systemPrompt().includes(anthropic)).toBe(false)
  })

  test("asks Claude for tool_choice auto and Gemini for JSON mode", () => {
    const system = systemPrompt()
    const claude = buildAnthropicRequest({
      model: "claude-sonnet-4-5",
      system,
      messages: [{ role: "user", content: "Teach me delta." }],
    })
    expect(claude.system).toBe(system)
    expect(claude.tool_choice).toEqual({ type: "auto" })
    expect(JSON.stringify(claude.tool_choice)).toBe('{"type":"auto"}')
    expect(claude.tools[0]?.strict).toBe(true)
    expect(JSON.stringify(claude.tools[0]?.input_schema)).toContain("additionalProperties")
    expect(JSON.stringify(claude.tool_choice)).not.toContain('"tool"')
    expect(JSON.stringify(claude.tool_choice)).not.toContain('"any"')

    const gemini = buildGeminiRequest({
      system,
      contents: [{ role: "user", parts: [{ text: "Teach me delta." }] }],
    })
    expect(gemini.systemInstruction.parts[0]?.text).toBe(system)
    expect(gemini.generationConfig.responseMimeType).toBe("application/json")
    expect(JSON.stringify(gemini.generationConfig.responseSchema)).not.toContain("additionalProperties")
    expect(gemini.generationConfig.responseSchema.properties.skills.items.properties.score).toEqual({
      type: "integer",
      minimum: 0,
      maximum: 5,
    })
  })
})
