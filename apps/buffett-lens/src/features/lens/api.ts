import type { Comparison, Health, Study } from "@/features/lens/types"

export async function fetchHealth(): Promise<Health | null> {
  try {
    const response = await fetch("/api/health")
    if (!response.ok) return null
    return (await response.json()) as Health
  } catch {
    return null
  }
}

export async function analyze(ticker: string, market: string, sample: boolean): Promise<Study> {
  const response = await fetch("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticker, market, sample }),
  })
  const body = (await response.json().catch(() => ({}))) as { detail?: string }
  if (!response.ok) {
    throw new Error(body.detail || `The study did not run (${response.status}).`)
  }
  return body as Study
}

export async function compareProviders(ticker: string, market: string, sample: boolean): Promise<Comparison> {
  const response = await fetch("/api/compare", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticker, market, sample }),
  })
  const body = (await response.json().catch(() => ({}))) as { detail?: string }
  if (!response.ok) {
    throw new Error(body.detail || `The comparison did not run (${response.status}).`)
  }
  return body as Comparison
}
