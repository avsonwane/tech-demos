export const PHASES = ["diagnostic", "tutoring", "review", "final_test", "complete"] as const

export type Phase = (typeof PHASES)[number]

export type Skill = {
  id: string
  name: string
  score: number
  focus: boolean
}

export type FinalTest = {
  score: number | null
  summary: string
}

export type SkillMap = {
  topic: string
  phase: Phase
  skills: Skill[]
  reviewDue: boolean
  reviewNote: string
  finalTest: FinalTest | null
}

export type SkillMapUpdate = {
  message: string
  skills: Skill[]
  phase: Phase
  reviewDue: boolean
  reviewNote: string
  finalTest: FinalTest | null
}

export type ChatMessage = {
  role: "user" | "assistant"
  content: string
}

export type TurnRequest = {
  topic: string
  sample: boolean
  history: ChatMessage[]
  map: SkillMap
  message: string
}

export type TurnResponse = {
  message: string
  map: SkillMap
  mode: "sample" | "anthropic" | "gemini"
  modeLabel: string
  repaired: boolean
  warning: string | null
  sampleReply: string | null
  sampleDone: boolean
}
