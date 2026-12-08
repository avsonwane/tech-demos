import { PHASES, type FinalTest, type Phase, type Skill, type SkillMap, type SkillMapUpdate } from "./types.ts"

const LEVELS = [
  "unaware",
  "heard of it",
  "can follow along",
  "can do with help",
  "can do independently",
  "can teach it",
] as const

export function emptyMap(topic: string): SkillMap {
  return {
    topic: topic.trim(),
    phase: "diagnostic",
    skills: [],
    reviewDue: false,
    reviewNote: "",
    finalTest: null,
  }
}

export function levelLabel(score: number): string {
  return LEVELS[score] ?? LEVELS[0]
}

export function overallPercent(skills: Skill[]): number {
  if (skills.length === 0) return 0
  const sum = skills.reduce((total, skill) => total + skill.score, 0)
  return Math.round((sum / (skills.length * 5)) * 100)
}

export function blockBar(score: number): string {
  const filled = Math.max(0, Math.min(10, score * 2))
  return "█".repeat(filled) + "░".repeat(10 - filled)
}

export function renderMap(map: SkillMap): string {
  const percent = overallPercent(map.skills)
  const overallFilled = Math.max(0, Math.min(10, Math.round(percent / 10)))
  const overall = "█".repeat(overallFilled) + "░".repeat(10 - overallFilled)
  const lines = map.skills.map((skill) => {
    const name = skill.name.padEnd(20, " ")
    const mark = skill.focus ? "  <- current focus" : ""
    return `${name}[${blockBar(skill.score)}]  ${skill.score}/5${mark}`
  })
  return [
    `Topic: ${map.topic}    overall: ${overall} ${percent}%`,
    "-".repeat(64),
    ...lines,
    "-".repeat(64),
  ].join("\n")
}

function isPhase(value: string): value is Phase {
  return (PHASES as readonly string[]).includes(value)
}

function cleanSkill(raw: Skill): Skill | null {
  if (typeof raw.id !== "string" || typeof raw.name !== "string") return null
  const id = raw.id.trim()
  const name = raw.name.trim()
  if (!id || !name) return null
  if (typeof raw.score !== "number" || !Number.isInteger(raw.score) || raw.score < 0 || raw.score > 5) {
    return null
  }
  if (typeof raw.focus !== "boolean") return null
  return { id, name, score: raw.score, focus: raw.focus }
}

function cleanFinal(raw: FinalTest | null, previous: FinalTest | null): FinalTest | null {
  if (!raw) return previous
  const summary = typeof raw.summary === "string" ? raw.summary.trim() : ""
  const score = raw.score
  if (score === null && !summary) return previous
  if (score !== null && (typeof score !== "number" || !Number.isInteger(score) || score < 0 || score > 100)) {
    return previous
  }
  return { score, summary }
}

export function reduceSkillMap(prev: SkillMap, update: SkillMapUpdate | null): SkillMap {
  if (update === null) return prev

  const next = new Map<string, Skill>()
  for (const skill of prev.skills) next.set(skill.id, { ...skill, focus: false })

  let focusId: string | null = null
  for (const raw of update.skills) {
    const skill = cleanSkill(raw)
    if (!skill) continue
    next.set(skill.id, { ...skill, focus: false })
    if (skill.focus) focusId = skill.id
  }
  if (focusId) {
    const focused = next.get(focusId)
    if (focused) next.set(focusId, { ...focused, focus: true })
  }

  return {
    topic: prev.topic,
    phase: isPhase(update.phase) ? update.phase : prev.phase,
    skills: [...next.values()],
    reviewDue: typeof update.reviewDue === "boolean" ? update.reviewDue : prev.reviewDue,
    reviewNote: typeof update.reviewNote === "string" ? update.reviewNote.trim() : prev.reviewNote,
    finalTest: cleanFinal(update.finalTest, prev.finalTest),
  }
}

export function isSkillMap(value: unknown): value is SkillMap {
  if (!value || typeof value !== "object") return false
  const map = value as SkillMap
  if (typeof map.topic !== "string") return false
  if (!isPhase(map.phase)) return false
  if (!Array.isArray(map.skills)) return false
  if (typeof map.reviewDue !== "boolean") return false
  if (typeof map.reviewNote !== "string") return false
  if (map.finalTest !== null) {
    if (!map.finalTest || typeof map.finalTest !== "object") return false
    if (map.finalTest.score !== null && typeof map.finalTest.score !== "number") return false
    if (typeof map.finalTest.summary !== "string") return false
  }
  return map.skills.every((skill) => cleanSkill(skill) !== null)
}
