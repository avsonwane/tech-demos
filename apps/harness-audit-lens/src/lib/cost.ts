export type PriceTable = {
  inputPerMillion: number
  outputPerMillion: number
  cacheWritePerMillion: number
  cacheReadPerMillion: number
}

/** Claude Sonnet 4.5 standard global list prices, USD per million tokens. */
export const DEFAULT_PRICES: PriceTable = {
  inputPerMillion: 3,
  outputPerMillion: 15,
  cacheWritePerMillion: 3.75,
  cacheReadPerMillion: 0.3,
}

export type TokenUsage = {
  inputTokens: number
  outputTokens: number
  cacheWriteTokens?: number
  cacheReadTokens?: number
}

export function estimateCost(usage: TokenUsage, prices: PriceTable): number {
  const input = finite(usage.inputTokens) * finite(prices.inputPerMillion)
  const output = finite(usage.outputTokens) * finite(prices.outputPerMillion)
  const cacheWrite = finite(usage.cacheWriteTokens) * finite(prices.cacheWritePerMillion)
  const cacheRead = finite(usage.cacheReadTokens) * finite(prices.cacheReadPerMillion)
  return (input + output + cacheWrite + cacheRead) / 1_000_000
}

function finite(value: number | undefined): number {
  if (typeof value !== "number" || !Number.isFinite(value)) return 0
  return value
}
