import { expect, test } from "bun:test"
import { formatCell, verdictWord } from "./format.ts"

test("formatCell renders blanks and whole numbers", () => {
  expect(formatCell(null)).toBe("—")
  expect(formatCell(190)).toBe("190")
  expect(formatCell("Ada North")).toBe("Ada North")
})

test("verdictWord names the three marks", () => {
  expect(verdictWord("correct")).toBe("Correct")
  expect(verdictWord("incorrect")).toBe("Incorrect")
  expect(verdictWord("ungraded")).toBe("Not graded")
})
