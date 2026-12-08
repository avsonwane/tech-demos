import type { SkillMap, TurnResponse } from "@/features/tutor/types"

export type Health = {
  provider: string
  model: string | null
  configured: boolean
  sampleReady: boolean
}

export async function fetchHealth(): Promise<Health> {
  const response = await fetch("/api/health")
  if (!response.ok) throw new Error("The tutor service is not reachable.")
  return response.json() as Promise<Health>
}

export async function postTurn(body: {
  topic: string
  sample: boolean
  history: { role: "user" | "assistant"; content: string }[]
  map: SkillMap
  message: string
}): Promise<TurnResponse> {
  const response = await fetch("/api/turn", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  })
  const data = (await response.json().catch(() => null)) as { error?: string } | TurnResponse | null
  if (!response.ok) {
    const message = data && "error" in data && typeof data.error === "string" ? data.error : "The tutor could not answer."
    throw new Error(message)
  }
  return data as TurnResponse
}
