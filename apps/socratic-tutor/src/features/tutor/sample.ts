import { renderMap } from "./reduce.ts"
import type { Skill, SkillMap, SkillMapUpdate } from "./types.ts"

export const SAMPLE_TOPIC = "Options greeks"

export const SAMPLE_OPENING =
  "Teach me options greeks. I want a proper lesson, not a quick answer."

const NAMES: [string, string][] = [
  ["delta", "Delta"],
  ["gamma", "Gamma"],
  ["theta", "Theta"],
  ["vega", "Vega"],
  ["rho", "Rho"],
]

function skills(scores: Record<string, number>, focus: string | null): Skill[] {
  return NAMES.map(([id, name]) => ({
    id,
    name,
    score: scores[id] ?? 0,
    focus: id === focus,
  }))
}

function update(partial: {
  message: string
  scores: Record<string, number>
  focus?: string | null
  phase: SkillMapUpdate["phase"]
  reviewDue?: boolean
  reviewNote?: string
  finalScore?: number | null
  finalSummary?: string
  active?: boolean
}): SkillMapUpdate {
  const active = partial.active ?? false
  const score = partial.finalScore
  return {
    message: partial.message,
    skills: skills(partial.scores, partial.focus ?? null),
    phase: partial.phase,
    reviewDue: partial.reviewDue ?? false,
    reviewNote: partial.reviewNote ?? "",
    finalTest:
      active || (typeof score === "number" && score >= 0)
        ? { score: typeof score === "number" && score >= 0 ? score : null, summary: partial.finalSummary ?? "" }
        : null,
  }
}

const ZERO = { delta: 0, gamma: 0, theta: 0, vega: 0, rho: 0 }

export type SampleTurn = {
  student: string
  tutor: string
  update: SkillMapUpdate
}

function mapAfter(partial: Parameters<typeof update>[0]): string {
  const next = update(partial)
  const map: SkillMap = {
    topic: SAMPLE_TOPIC,
    phase: next.phase,
    skills: next.skills,
    reviewDue: next.reviewDue,
    reviewNote: next.reviewNote,
    finalTest: next.finalTest,
  }
  return renderMap(map)
}

const placed = { delta: 2, gamma: 2, theta: 2, vega: 2, rho: 0 }
const taught = { delta: 2, gamma: 3, theta: 2, vega: 2, rho: 0 }

export const SAMPLE_TURNS: SampleTurn[] = [
  {
    student: SAMPLE_OPENING,
    tutor:
      "We'll do this as a real lesson. I'll ask a few questions, one at a time, to see what you already know. I won't teach until that diagnostic is done.\n\nWhen the underlying price rises, what happens to the price of a call, and which greek names that sensitivity?",
    update: update({
      message: "diagnostic",
      scores: ZERO,
      phase: "diagnostic",
    }),
  },
  {
    student: "The call becomes more valuable. That sensitivity is delta. Call delta sits between 0 and 1.",
    tutor:
      "Delta is the right name.\n\nGamma is often called the greek of delta. If delta is the slope of option price against the stock, what does gamma measure?",
    update: update({
      message: "diagnostic",
      scores: { ...ZERO, delta: 2 },
      phase: "diagnostic",
    }),
  },
  {
    student: "Gamma measures how much delta changes when the stock price moves. It is the curvature.",
    tutor:
      "That's the shape of it.\n\nA long option can lose value as time passes even when the stock is unchanged. Which greek is that, and is a long call's value for it positive or negative?",
    update: update({
      message: "diagnostic",
      scores: { ...ZERO, delta: 2, gamma: 2 },
      phase: "diagnostic",
    }),
  },
  {
    student: "Theta. A long call has negative theta, because time passing hurts the long option.",
    tutor:
      "One harder placement question.\n\nVega is not the stock getting more volatile today. What does vega measure, and why can two calls with the same delta have very different vegas?",
    update: update({
      message: "diagnostic",
      scores: { ...ZERO, delta: 2, gamma: 2, theta: 2 },
      phase: "diagnostic",
    }),
  },
  {
    student:
      "Vega is sensitivity to implied volatility. A longer-dated call usually has more vega than a short-dated one at the same delta, because there is more time for volatility to matter.",
    tutor: "",
    update: update({
      message: "teaching",
      scores: placed,
      focus: "gamma",
      phase: "tutoring",
    }),
  },
  {
    student:
      "Gamma has to be positive. Delta rose when the stock rose, which is what positive gamma means. Negative gamma would mean delta fell as the stock rose.",
    tutor:
      "A long call's gamma does not stay large everywhere. Take one that is deep in the money with almost no time left. What happens to gamma there, and does the sign flip?",
    update: update({
      message: "teaching",
      scores: placed,
      focus: "gamma",
      phase: "tutoring",
    }),
  },
  {
    student:
      "The sign stays positive for a long call. Gamma gets small deep in the money with no time left, because delta is already near 1. Gamma is largest near at-the-money, especially close to expiration.",
    tutor: "",
    update: update({
      message: "review",
      scores: taught,
      focus: "theta",
      phase: "review",
      reviewDue: true,
      reviewNote: "Revisit theta against a move in implied volatility.",
    }),
  },
  {
    student:
      "Vega explains a loss from implied volatility falling. Theta does not. Theta is calendar time passing. Delta does not either, because the stock did not move.",
    tutor:
      "Review held. Theta stays where the diagnostic put it.\n\nThis recorded lesson now runs the mixed assessment so you can see a score. A live session would not do that until every subskill was at 4.\n\nYou are long a 30-day at-the-money call. A week passes, the stock is unchanged, and implied volatility falls. Which greeks hurt, which one may barely have moved, and what do you expect from gamma?",
    update: update({
      message: "final",
      scores: taught,
      focus: "gamma",
      phase: "final_test",
      active: true,
      finalSummary: "",
    }),
  },
  {
    student:
      "Theta and vega both hurt. Delta should be nearly unchanged because the stock did not move. Gamma should be higher than a week ago because expiration is closer and the option is still at the money.",
    tutor: "",
    update: update({
      message: "summary",
      scores: taught,
      phase: "complete",
      finalScore: 60,
      finalSummary: "Three of the five ideas in that question held. Rho is still unaware, and nothing is independent yet.",
      active: true,
    }),
  },
]

const diagnosticMap = mapAfter({
  message: "teaching",
  scores: placed,
  focus: "gamma",
  phase: "tutoring",
})

SAMPLE_TURNS[4]!.tutor = `${diagnosticMap}

Diagnostic's done. Delta, gamma, theta, and vega are at "can follow along." Rho never came up, so it stays unaware.

I'd start with gamma. You can define it, and I want to see you use it. We can take rho first if you say so.

If the stock jumps and a call's delta rises with it, what has to be true of that call's gamma?`

const reviewMap = mapAfter({
  message: "review",
  scores: taught,
  focus: "theta",
  phase: "review",
  reviewDue: true,
  reviewNote: "Revisit theta against a move in implied volatility.",
})

SAMPLE_TURNS[6]!.tutor = `That holds. Gamma moves to "can do with help": two checks, both still with me in the room, so not independent yet.

${reviewMap}

Before the next gamma step, an earlier item. You said a long call's theta is negative. The stock is unchanged and implied volatility falls. Which greek explains the loss, and which one does not?`

const finalMap = mapAfter({
  message: "summary",
  scores: taught,
  phase: "complete",
  finalScore: 60,
  finalSummary: "Three of the five ideas in that question held. Rho is still unaware, and nothing is independent yet.",
  active: true,
})

SAMPLE_TURNS[8]!.tutor = `You named theta and vega as the losses and left delta flat. Gamma rising as an at-the-money option approaches expiry is the right direction.

${finalMap}

Score 60 out of 100. Weakest: rho, still unaware, and the fact that nothing here is independent yet.

The course is not finished. The skill's bar is 4 out of 5 on every subskill before this quiz counts as mastery.`

export function sampleTurn(priorAssistantCount: number): {
  tutor: string
  update: SkillMapUpdate
  sampleReply: string | null
  done: boolean
} | null {
  const turn = SAMPLE_TURNS[priorAssistantCount]
  if (!turn) return null
  const next = SAMPLE_TURNS[priorAssistantCount + 1]
  return {
    tutor: turn.tutor,
    update: turn.update,
    sampleReply: next?.student ?? null,
    done: !next,
  }
}
