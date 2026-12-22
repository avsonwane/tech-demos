import { normalizeWeights } from "./math"

export type HoldingInput = {
  ticker: string
  shares?: number
  value?: number
}

export type TradeTodayResult = {
  total: number
  weights: number[]
  maxDrift: number
  insideBand: boolean
  action: "hold" | "rebalance"
  orders: { ticker: string; side: "buy" | "sell" | "hold"; amount: number }[]
  estimatedCost: number
}

export function tradeToday(opts: {
  tickers: string[]
  holdings: HoldingInput[]
  prices: Record<string, number>
  targetWeights: number[]
  band: number
  costPerSide: number
}): TradeTodayResult {
  const tw = normalizeWeights(opts.targetWeights)
  const values = opts.tickers.map((ticker) => {
    const h = opts.holdings.find((x) => x.ticker === ticker)
    if (!h) return 0
    if (h.value != null && Number.isFinite(h.value)) return h.value
    const px = opts.prices[ticker]
    const shares = h.shares ?? 0
    return shares * (px ?? 0)
  })
  const total = values.reduce((a, b) => a + b, 0)
  const weights = total > 0 ? values.map((v) => v / total) : tw.slice()
  let maxDrift = 0
  for (let i = 0; i < weights.length; i++) {
    maxDrift = Math.max(maxDrift, Math.abs(weights[i] - tw[i]))
  }
  const insideBand = maxDrift < opts.band
  const orders = opts.tickers.map((ticker, i) => {
    if (insideBand || total <= 0) return { ticker, side: "hold" as const, amount: 0 }
    const delta = tw[i] * total - values[i]
    if (Math.abs(delta) < 1e-8) return { ticker, side: "hold" as const, amount: 0 }
    return {
      ticker,
      side: delta > 0 ? ("buy" as const) : ("sell" as const),
      amount: Math.abs(delta),
    }
  })
  const traded = orders.reduce((a, o) => a + o.amount, 0)
  return {
    total,
    weights,
    maxDrift,
    insideBand,
    action: insideBand ? "hold" : "rebalance",
    orders,
    estimatedCost: insideBand ? 0 : traded * opts.costPerSide,
  }
}
