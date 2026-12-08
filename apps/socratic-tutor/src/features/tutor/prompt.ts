import { readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

const SKILL_FILE = join(dirname(fileURLToPath(import.meta.url)), "../../../skill/SKILL.md")

export function skillFilePath(): string {
  return SKILL_FILE
}

export function systemPrompt(): string {
  return readFileSync(SKILL_FILE, "utf8")
}

const SHARED = [
  "APP NOTE (not part of the Socratic Tutor skill): Follow the system skill.",
  "Put the words the student should read in message.",
  "List every subskill you are tracking, with id, name, score, and focus.",
  "Scores are integers from 0 to 5.",
  "phase is diagnostic, tutoring, review, final_test, or complete.",
  "review_due is true only when this turn is a spaced review.",
  "final_test.score is an integer from 0 to 100, or -1 when there is no score yet.",
  "final_test.active is true while the mastery quiz is in progress or being scored.",
  "The skill decides how you teach. This note only feeds the panel.",
].join(" ")

export function extraMessage(provider: "anthropic" | "gemini"): string {
  const channel =
    provider === "gemini"
      ? "Reply with only the JSON object for the panel."
      : "Also call record_skill_map so this app can mirror the map."
  return `${SHARED} ${channel}`
}

export const EXTRA_ACK =
  "I will follow the Socratic Tutor skill, and I will mirror the skill map for the panel."

export function repairNote(reason: string): string {
  return `APP NOTE (repair, not part of the Socratic Tutor skill): the skill-map payload was missing or invalid (${reason}). Send it once, with the student-facing words in message and scores as integers from 0 to 5.`
}
