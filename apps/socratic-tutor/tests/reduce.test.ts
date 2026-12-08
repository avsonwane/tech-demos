import { describe, expect, test } from "bun:test"

import { emptyMap, overallPercent, reduceSkillMap } from "../src/features/tutor/reduce.ts"
import { SAMPLE_TURNS, sampleTurn } from "../src/features/tutor/sample.ts"
import type { SkillMap, SkillMapUpdate } from "../src/features/tutor/types.ts"

function update(partial: Partial<SkillMapUpdate> & Pick<SkillMapUpdate, "message">): SkillMapUpdate {
  return {
    skills: [],
    phase: "diagnostic",
    reviewDue: false,
    reviewNote: "",
    finalTest: null,
    ...partial,
  }
}

describe("skill map reducer", () => {
  test("leaves the map untouched when the update is missing", () => {
    const prev = emptyMap("SQL joins")
    expect(reduceSkillMap(prev, null)).toBe(prev)
  })

  test("adds skills, keeps omitted ones, and rejects a bad score", () => {
    const prev = reduceSkillMap(
      emptyMap("Options greeks"),
      update({
        message: "start",
        phase: "diagnostic",
        skills: [
          { id: "delta", name: "Delta", score: 2, focus: false },
          { id: "gamma", name: "Gamma", score: 1, focus: true },
        ],
      }),
    )
    const next = reduceSkillMap(
      prev,
      update({
        message: "next",
        phase: "tutoring",
        skills: [
          { id: "delta", name: "Delta", score: 9, focus: false },
          { id: "gamma", name: "Gamma", score: 3, focus: false },
          { id: "theta", name: "Theta", score: 2, focus: true },
          { id: "rho", name: " ", score: 1, focus: true },
        ],
      }),
    )
    expect(next.skills.map((skill) => [skill.id, skill.score, skill.focus])).toEqual([
      ["delta", 2, false],
      ["gamma", 3, false],
      ["theta", 2, true],
    ])
    expect(next.phase).toBe("tutoring")
    expect(overallPercent(next.skills)).toBe(Math.round(((2 + 3 + 2) / 15) * 100))
  })

  test("keeps an unknown phase and the previous final score", () => {
    const prev: SkillMap = {
      ...emptyMap("Bayesian probability"),
      phase: "tutoring",
      finalTest: { score: 40, summary: "Prior is still fuzzy." },
    }
    const next = reduceSkillMap(
      prev,
      update({
        message: "again",
        phase: "nope" as SkillMapUpdate["phase"],
        finalTest: { score: 140, summary: "no" },
      }),
    )
    expect(next.phase).toBe("tutoring")
    expect(next.finalTest).toEqual({ score: 40, summary: "Prior is still fuzzy." })
  })

  test("last duplicate id wins and only one skill stays in focus", () => {
    const next = reduceSkillMap(
      emptyMap("SQL joins"),
      update({
        message: "joins",
        skills: [
          { id: "inner", name: "Inner", score: 1, focus: true },
          { id: "inner", name: "Inner join", score: 2, focus: false },
          { id: "left", name: "Left join", score: 3, focus: true },
        ],
      }),
    )
    expect(next.skills).toEqual([
      { id: "inner", name: "Inner join", score: 2, focus: false },
      { id: "left", name: "Left join", score: 3, focus: true },
    ])
  })

  test("toggles the spaced-review flag", () => {
    const on = reduceSkillMap(emptyMap("Options greeks"), update({ message: "review", reviewDue: true, reviewNote: "Delta." }))
    expect(on.reviewDue).toBe(true)
    expect(on.reviewNote).toBe("Delta.")
    const off = reduceSkillMap(on, update({ message: "back", reviewDue: false, reviewNote: "" }))
    expect(off.reviewDue).toBe(false)
    expect(off.reviewNote).toBe("")
  })

  test("plays the recorded options lesson through diagnostic, review, and the final score", () => {
    let map = emptyMap("Options greeks")
    const phases: string[] = []
    for (let index = 0; index < SAMPLE_TURNS.length; index += 1) {
      const turn = sampleTurn(index)
      expect(turn).not.toBeNull()
      if (!turn) return
      map = reduceSkillMap(map, turn.update)
      phases.push(map.phase)
      if (index < SAMPLE_TURNS.length - 1) {
        expect(turn.tutor.trim().endsWith("?")).toBe(true)
        expect(turn.tutor.split("?").length - 1).toBe(1)
      }
    }
    expect(phases).toContain("diagnostic")
    expect(phases).toContain("tutoring")
    expect(phases).toContain("review")
    expect(phases).toContain("final_test")
    expect(map.phase).toBe("complete")
    expect(map.reviewDue).toBe(false)
    expect(map.finalTest?.score).toBe(60)
    expect(map.finalTest?.summary).toContain("Rho")
    expect(map.skills.find((skill) => skill.id === "gamma")?.score).toBe(3)
    expect(map.skills.find((skill) => skill.id === "rho")?.score).toBe(0)
    expect(map.skills.find((skill) => skill.id === "delta")?.score).toBe(2)
    const review = SAMPLE_TURNS.find((turn) => turn.update.reviewDue)
    expect(review?.update.phase).toBe("review")
    expect(sampleTurn(SAMPLE_TURNS.length)).toBeNull()
  })
})
