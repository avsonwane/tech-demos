import { createHash } from "node:crypto"
import { readFileSync } from "node:fs"
import { describe, expect, test } from "bun:test"
import { fileURLToPath } from "node:url"
import { AUDIT_TOOL, OUTPUT_FORMAT, buildAuditRequest } from "./audit-prompt"

const vendor = fileURLToPath(new URL("../../vendor/anthropics-skills/", import.meta.url))

const hashes = {
  "harness-audit.md": "955df669fc73305b43e3972fa39b7bd34c6c6098d3e1603a29a3a86e6414bb55",
  "prompt-audit.md": "d30a3bbafe2c0f249793b1606dc75ebbe2f18fec9636cbda0d458903a41bd298",
} as const

describe("vendored guides", () => {
  for (const [name, hash] of Object.entries(hashes)) {
    test(`${name} is the upstream bytes and the request block`, () => {
      const guide = readFileSync(`${vendor}${name}`, "utf8")
      expect(createHash("sha256").update(guide).digest("hex")).toBe(hash)
      const request = buildAuditRequest({
        guide,
        model: "claude-sonnet-4-5",
        systemPrompt: "prompt",
        harness: "harness",
      })
      expect(request.system[0]?.text).toBe(guide)
      expect(request.system[1]?.text).toBe(OUTPUT_FORMAT)
      expect(request.system[0]?.text.includes(OUTPUT_FORMAT)).toBe(false)
      expect(request.tool_choice).toEqual({ type: "auto" })
      expect(request.tools[0]).toBe(AUDIT_TOOL)
      expect(AUDIT_TOOL.strict).toBe(true)
      expect(JSON.stringify(request.tool_choice)).not.toContain('"tool"')
      expect(JSON.stringify(request.tool_choice)).not.toContain('"any"')
    })
  }

  test("the skill license is the Apache 2.0 text", () => {
    const license = readFileSync(`${vendor}LICENSE.txt`, "utf8")
    expect(license).toContain("Apache License")
    expect(license).toContain("Version 2.0")
  })
})
