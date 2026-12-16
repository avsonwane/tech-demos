import { applyPatch, createPatch, parsePatch, type StructuredPatch } from "diff"
import { stripFences } from "./text"

export type DiffSkip = { index: number; reason: string }

export type ApplyState = {
  prompt: string
  harness: string
  skipped: DiffSkip[]
}

export function unifiedDiff(file: string, before: string, after: string, context = 3): string {
  if (before === after) return ""
  const patch = createPatch(file, before, after, "", "", { context })
  return patch.endsWith("\n") ? patch : `${patch}\n`
}

export function applyUnifiedDiffs(
  prompt: string,
  harness: string,
  diffs: string[],
  fuzzFactor = 2,
): ApplyState {
  let nextPrompt = prompt
  let nextHarness = harness
  const skipped: DiffSkip[] = []
  diffs.forEach((raw, index) => {
    const text = stripFences(raw).trim()
    if (!text) {
      skipped.push({ index, reason: "Empty diff." })
      return
    }
    const body = text.endsWith("\n") ? text : `${text}\n`
    const patches = parsePatch(body).filter((patch) => patch.hunks.length > 0)
    if (patches.length === 0) {
      skipped.push({ index, reason: "No hunks found." })
      return
    }
    let missed = false
    for (const patch of patches) {
      const applied = applyOne(nextPrompt, nextHarness, patch, fuzzFactor)
      if (!applied.ok) {
        missed = true
        continue
      }
      nextPrompt = applied.prompt
      nextHarness = applied.harness
    }
    if (missed) skipped.push({ index, reason: "A hunk did not match." })
  })
  return { prompt: nextPrompt, harness: nextHarness, skipped }
}

function applyOne(
  prompt: string,
  harness: string,
  patch: StructuredPatch,
  fuzzFactor: number,
): { ok: true; prompt: string; harness: string } | { ok: false } {
  const target = targetOf(patch)
  if (target === "harness") {
    const applied = applyPatch(harness, patch, { fuzzFactor })
    if (applied === false) return { ok: false }
    return { ok: true, prompt, harness: applied }
  }
  if (target === "prompt") {
    const applied = applyPatch(prompt, patch, { fuzzFactor })
    if (applied === false) return { ok: false }
    return { ok: true, prompt: applied, harness }
  }
  const onPrompt = applyPatch(prompt, patch, { fuzzFactor })
  if (onPrompt !== false) return { ok: true, prompt: onPrompt, harness }
  const onHarness = applyPatch(harness, patch, { fuzzFactor })
  if (onHarness !== false) return { ok: true, prompt, harness: onHarness }
  return { ok: false }
}

function targetOf(patch: StructuredPatch): "prompt" | "harness" | null {
  const names = [patch.oldFileName, patch.newFileName]
  for (const name of names) {
    if (!name) continue
    const base = name.split("/").pop() ?? name
    if (base === "system-prompt.txt") return "prompt"
    if (base === "harness.json") return "harness"
  }
  return null
}
