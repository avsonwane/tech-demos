import { describe, expect, test } from "bun:test"
import { pairBudget } from "./budget"
import { DEFAULT_PRICES, estimateCost } from "./cost"
import { readHarnessFlags } from "./flags"
import { supportHarness } from "./presets"
import { SAMPLE_COMPARISON, SAMPLE_REVISED } from "./sample"

describe("cost math", () => {
  test("prices the sample recording from its token counts", () => {
    expect(estimateCost(SAMPLE_COMPARISON.original, DEFAULT_PRICES)).toBeCloseTo(0.0225, 10)
    expect(estimateCost(SAMPLE_COMPARISON.revised, DEFAULT_PRICES)).toBeCloseTo(0.0078, 10)
  })

  test("counts cache write and cache read on their own rates", () => {
    const cost = estimateCost(
      { inputTokens: 1_000_000, outputTokens: 0, cacheWriteTokens: 1_000_000, cacheReadTokens: 2_000_000 },
      DEFAULT_PRICES,
    )
    expect(cost).toBeCloseTo(3 + 3.75 + 0.6, 10)
  })

  test("treats a missing or non-finite count as zero", () => {
    expect(estimateCost({ inputTokens: Number.NaN, outputTokens: 1_000_000 }, DEFAULT_PRICES)).toBeCloseTo(15, 10)
  })

  test("the support preset stays under the call cap after the sample revision", () => {
    const pair = pairBudget(readHarnessFlags(supportHarness), readHarnessFlags(SAMPLE_REVISED.harness))
    expect(pair).toEqual({ original: 12, revised: 6, total: 18, cap: 20, ok: true })
  })
})
