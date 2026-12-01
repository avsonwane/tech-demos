export function formatCell(value: string | number | null): string {
  if (value === null) return "—"
  if (typeof value === "number") {
    if (Number.isInteger(value)) return String(value)
    return value.toLocaleString("en-US", { maximumFractionDigits: 2 })
  }
  return value
}

export function verdictWord(marker: "correct" | "incorrect" | "ungraded"): string {
  if (marker === "correct") return "Correct"
  if (marker === "incorrect") return "Incorrect"
  return "Not graded"
}
