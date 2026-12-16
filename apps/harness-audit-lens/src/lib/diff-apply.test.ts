import { describe, expect, test } from "bun:test"
import { applyUnifiedDiffs, unifiedDiff } from "./diff-apply"
import { supportHarness, supportPrompt } from "./presets"
import { SAMPLE_FINDINGS, SAMPLE_REVISED } from "./sample"

describe("unified diff apply", () => {
  test("sample findings apply in order to the support-desk preset", () => {
    const applied = applyUnifiedDiffs(
      supportPrompt,
      supportHarness,
      SAMPLE_FINDINGS.map((finding) => finding.diff),
      0,
    )
    expect(applied.skipped).toEqual([])
    expect(applied.prompt).toBe(SAMPLE_REVISED.prompt)
    expect(applied.harness).toBe(SAMPLE_REVISED.harness)
    expect(applied.prompt).not.toContain("double-check")
    expect(applied.prompt).not.toContain("<brainstorm>")
    expect(applied.prompt).toContain("Refund a damaged item")
    expect(applied.harness).toContain('"reviewEveryToolCall": false')
    expect(applied.harness).toContain('"relookupAfterRefundOrEscalation": false')
    expect(applied.harness).not.toContain('"reviewer"')
  })

  test("each sample diff applies on its own", () => {
    for (const finding of SAMPLE_FINDINGS) {
      const applied = applyUnifiedDiffs(supportPrompt, supportHarness, [finding.diff], 0)
      expect(applied.skipped, finding.name).toEqual([])
      const changed = applied.prompt !== supportPrompt || applied.harness !== supportHarness
      expect(changed, finding.name).toBe(true)
    }
  })

  test("each sample quote is in the original paste", () => {
    const pasted = `${supportPrompt}\n${supportHarness}`
    for (const finding of SAMPLE_FINDINGS) {
      expect(pasted).toContain(finding.evidence)
      expect(finding.diff).toContain("@@")
    }
  })

  test("a hunk that does not match is skipped", () => {
    const diff = unifiedDiff("system-prompt.txt", "alpha\n", "beta\n")
    const applied = applyUnifiedDiffs("gamma\n", "harness\n", [diff], 0)
    expect(applied.prompt).toBe("gamma\n")
    expect(applied.skipped).toEqual([{ index: 0, reason: "A hunk did not match." }])
  })

  test("a fenced diff still applies", () => {
    const diff = unifiedDiff("harness.json", "one\n", "two\n")
    const applied = applyUnifiedDiffs("prompt\n", "one\n", ["```diff\n" + diff + "```"], 0)
    expect(applied.harness).toBe("two\n")
    expect(applied.skipped).toEqual([])
  })
})
